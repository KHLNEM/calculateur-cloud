"""
policies.py — Moteur de gouvernance / guardrails du Cloud Cost & Carbon Estimator
=================================================================================

Une plateforme self-service cloud sans garde-fous devient vite ingerable :
sur-couts, "shadow IT", non-conformite, fuites de donnees. Ce module implemente
un **Policy / Guardrails Engine** : un jeu de regles de conformite evaluees
automatiquement sur une configuration d'infrastructure.

Conception (volontairement proche d'un Policy-as-Code type OPA / Azure Policy) :
    - chaque regle = un objet `Policy` (id, libelle, severite, fonction de
      verification, message d'echec, remediation) ;
    - le moteur `evaluer(contexte)` parcourt toutes les regles et renvoie un
      score de conformite, la liste des regles passees et des violations.

Severites :
    - "Bloquante"     : la demande self-service doit etre REFUSEE tant que ce
                        n'est pas corrige (securite, souverainete, conformite).
    - "Avertissement" : la demande peut passer mais doit etre revue (FinOps,
                        bonnes pratiques).

Le `contexte` attendu par les regles :
    {
        "infra": {... cf. engine ...},
        "cout_total": float,                 # cout mensuel estime (USD)
        "tags": {"equipe": str, "projet": str, "mission": str},
        "stockage_public": bool,
        "chiffrement_actif": bool,
        "regions_autorisees": list[str],
        "budget_max": float,
        "donnees_sensibles": bool,
        "justification_surdimensionnement": bool,
    }
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import data


@dataclass(frozen=True)
class Policy:
    """Une regle de gouvernance.

    `verifier(contexte)` doit retourner (ok: bool, detail: str) ou `detail`
    precise le constat (ce qui a ete observe), affiche en cas d'echec.
    """
    id: str
    libelle: str
    severite: str                      # "Bloquante" | "Avertissement"
    verifier: Callable[[dict], tuple]
    remediation: str


# ===========================================================================
# Definition des regles
# ===========================================================================

def _check_tagging(ctx: dict) -> tuple:
    """Tagging obligatoire : equipe + projet + mission renseignes (non vides)."""
    tags = ctx.get("tags") or {}
    manquants = [k for k in ("equipe", "projet", "mission") if not (tags.get(k) or "").strip()]
    if manquants:
        return False, f"Tags manquants : {', '.join(manquants)}."
    return True, "Tags equipe / projet / mission presents."


def _check_stockage_public(ctx: dict) -> tuple:
    """Pas de stockage expose publiquement."""
    if ctx.get("stockage_public"):
        return False, "Le stockage est configure en acces public."
    return True, "Stockage non expose publiquement."


def _check_chiffrement(ctx: dict) -> tuple:
    """Chiffrement du stockage active (at-rest)."""
    if not ctx.get("chiffrement_actif", True):
        return False, "Le chiffrement au repos du stockage est desactive."
    return True, "Chiffrement au repos active."


def _check_region_autorisee(ctx: dict) -> tuple:
    """Region autorisee : la region de l'infra fait partie de la liste permise."""
    region = ctx["infra"]["region"]
    autorisees = ctx.get("regions_autorisees") or list(data.CARBONE_REGIONS.keys())
    if region not in autorisees:
        return False, f"Region '{region}' hors du perimetre autorise."
    return True, f"Region '{region}' autorisee."


def _check_souverainete(ctx: dict) -> tuple:
    """Souverainete : des donnees sensibles ne peuvent etre hebergees hors UE."""
    if not ctx.get("donnees_sensibles"):
        return True, "Pas de donnees sensibles declarees."
    region = ctx["infra"]["region"]
    if not data.CARBONE_REGIONS[region]["ue"]:
        juridiction = data.CARBONE_REGIONS[region]["juridiction"]
        return False, f"Donnees sensibles hebergees hors UE (juridiction {juridiction})."
    return True, "Donnees sensibles hebergees dans l'UE."


def _check_budget(ctx: dict) -> tuple:
    """Budget plafond : le cout mensuel estime ne depasse pas le seuil."""
    budget = ctx.get("budget_max")
    if not budget:
        return True, "Aucun plafond budgetaire defini."
    cout = ctx.get("cout_total", 0.0)
    if cout > budget:
        depassement = cout - budget
        return False, f"Cout estime {cout:.0f} $/mois > plafond {budget:.0f} $ (+{depassement:.0f} $)."
    return True, f"Cout {cout:.0f} $/mois sous le plafond {budget:.0f} $."


def _check_surdimensionnement(ctx: dict) -> tuple:
    """Type d'instance autorise : pas de taille surdimensionnee sans justification."""
    vms = ctx["infra"]["vms"]
    grosses = [t for t in data.TAILLES_SURDIMENSIONNEES if vms.get(t, 0) > 0]
    if grosses and not ctx.get("justification_surdimensionnement"):
        return False, f"Instances {', '.join(grosses)} sans justification de dimensionnement."
    return True, "Dimensionnement des instances conforme."


# Liste ordonnee des regles (bloquantes d'abord, par lisibilite).
POLICIES: list[Policy] = [
    Policy("souverainete", "Souverainete des donnees sensibles", "Bloquante",
           _check_souverainete,
           "Heberger les donnees sensibles dans une region UE (ex. France, Allemagne)."),
    Policy("region_autorisee", "Region autorisee", "Bloquante",
           _check_region_autorisee,
           "Selectionner une region figurant dans le perimetre autorise par la plateforme."),
    Policy("chiffrement", "Chiffrement au repos", "Bloquante",
           _check_chiffrement,
           "Activer le chiffrement at-rest (cle geree par le provider ou par le client)."),
    Policy("stockage_public", "Pas de stockage public", "Bloquante",
           _check_stockage_public,
           "Rendre le stockage prive et exposer via des acces controles (IAM, signed URLs)."),
    Policy("tagging", "Tagging obligatoire", "Avertissement",
           _check_tagging,
           "Renseigner les tags equipe / projet / mission pour le suivi des couts (showback)."),
    Policy("budget", "Respect du budget plafond", "Avertissement",
           _check_budget,
           "Reduire le perimetre, activer des reserved instances ou relever le plafond apres arbitrage."),
    Policy("surdimensionnement", "Dimensionnement justifie", "Avertissement",
           _check_surdimensionnement,
           "Justifier le besoin des instances Large ou appliquer un right-sizing."),
]


# ===========================================================================
# Moteur d'evaluation
# ===========================================================================

def evaluer(contexte: dict) -> dict:
    """Evalue toutes les regles sur le contexte et renvoie un rapport.

    Retour :
        {
            "score": float,                 # % de regles respectees
            "nb_total": int,
            "nb_ok": int,
            "violations": [                 # regles echouees
                {"id", "libelle", "severite", "detail", "remediation"}, ...
            ],
            "passees": [                    # regles respectees
                {"id", "libelle", "severite", "detail"}, ...
            ],
            "bloquantes": int,              # nb de violations bloquantes
            "avertissements": int,          # nb de violations d'avertissement
            "statut": str,                  # "Conforme" | "A revoir" | "Non conforme"
        }
    """
    violations, passees = [], []
    for p in POLICIES:
        ok, detail = p.verifier(contexte)
        if ok:
            passees.append({"id": p.id, "libelle": p.libelle,
                            "severite": p.severite, "detail": detail})
        else:
            violations.append({"id": p.id, "libelle": p.libelle,
                               "severite": p.severite, "detail": detail,
                               "remediation": p.remediation})

    nb_total = len(POLICIES)
    nb_ok = len(passees)
    score = (nb_ok / nb_total * 100) if nb_total else 100.0
    bloquantes = sum(1 for v in violations if v["severite"] == "Bloquante")
    avertissements = sum(1 for v in violations if v["severite"] == "Avertissement")

    if bloquantes > 0:
        statut = "Non conforme"
    elif avertissements > 0:
        statut = "A revoir"
    else:
        statut = "Conforme"

    return {
        "score": score,
        "nb_total": nb_total,
        "nb_ok": nb_ok,
        "violations": violations,
        "passees": passees,
        "bloquantes": bloquantes,
        "avertissements": avertissements,
        "statut": statut,
    }
