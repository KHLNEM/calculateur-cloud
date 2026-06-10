"""
engine.py — Moteur de calcul du Cloud Cost & Carbon Estimator
=============================================================

Toute la logique de calcul (cout, carbone, comparaisons, optimisation,
recommandations) vit ici. Le moteur est :
    - deterministe : memes entrees => memes sorties, aucune IA, aucune API ;
    - testable : fonctions courtes a entrees/sorties claires ;
    - source-unique : il ne lit QUE les hypotheses de data.py.

Convention de structure d'une "infra" (dictionnaire) :
    {
        "vms": {"Small": int, "Medium": int, "Large": int},
        "stockage_go": float,
        "region": str,      # cle de data.CARBONE_REGIONS
        "provider": str,    # "AWS" | "Azure" | "GCP"
    }
"""

from __future__ import annotations

import data


# ===========================================================================
# Helpers d'entree (robustesse face aux saisies vides / nulles)
# ===========================================================================

def _vms_propres(vms: dict | None) -> dict:
    """Normalise le dictionnaire de VMs : garantit les 3 cles, entiers >= 0.

    Protege le moteur contre des saisies vides (None), partielles ou negatives.
    """
    vms = vms or {}
    propre = {}
    for taille in data.TAILLES_VM:
        try:
            n = int(vms.get(taille, 0) or 0)
        except (TypeError, ValueError):
            n = 0
        propre[taille] = max(0, n)
    return propre


def _stockage_propre(stockage_go) -> float:
    """Normalise le volume de stockage : float >= 0 (0 si saisie invalide)."""
    try:
        v = float(stockage_go or 0)
    except (TypeError, ValueError):
        v = 0.0
    return max(0.0, v)


# ===========================================================================
# 1. COUT
# ===========================================================================

def cout_compute_mensuel(vms: dict, provider: str) -> float:
    """Cout mensuel du compute (VMs) en USD pour un provider donne.

    Hypothese : facturation on-demand 24/7 => HEURES_PAR_MOIS heures/mois.
    cout = somme sur les tailles de (nb_vms * prix_horaire * heures_par_mois).
    """
    vms = _vms_propres(vms)
    grille = data.VM_PRIX_HORAIRE_USD[provider]
    total = 0.0
    for taille, nb in vms.items():
        total += nb * grille[taille] * data.HEURES_PAR_MOIS
    return total


def cout_stockage_mensuel(stockage_go, provider: str) -> float:
    """Cout mensuel du stockage en USD = Go * prix_go_mois du provider."""
    stockage_go = _stockage_propre(stockage_go)
    return stockage_go * data.STOCKAGE_PRIX_GO_MOIS_USD[provider]


def cout_mensuel(vms: dict, stockage_go, provider: str) -> dict:
    """Cout mensuel detaille en USD : compute, stockage, total.

    Retourne un dict pour permettre l'affichage de la decomposition
    (utile en FinOps : savoir si le cout est porte par le compute ou le stockage).
    """
    compute = cout_compute_mensuel(vms, provider)
    stockage = cout_stockage_mensuel(stockage_go, provider)
    return {
        "compute": compute,
        "stockage": stockage,
        "total": compute + stockage,
    }


# ===========================================================================
# 2. ENERGIE & CARBONE
# ===========================================================================

def energie_mensuelle_kwh(vms: dict) -> float:
    """Energie electrique mensuelle (kWh) consommee par le parc de VMs.

    Chaine documentee (cf. data.py) :
        puissance_totale_W = somme(nb_vms * puissance_unitaire_W)
        energie_kWh = (puissance_totale_W / 1000) * PUE * HEURES_PAR_MOIS

    Le PUE (~1.2) capte le surcout energetique du datacenter (refroidissement,
    pertes). L'energie ne depend PAS du provider ni de la region : seul le
    carbone variera ensuite selon l'intensite du reseau electrique.
    """
    vms = _vms_propres(vms)
    puissance_totale_w = 0.0
    for taille, nb in vms.items():
        puissance_totale_w += nb * data.VM_TYPES[taille]["puissance_watts"]
    puissance_kw = puissance_totale_w / 1000.0
    return puissance_kw * data.PUE_DATACENTER * data.HEURES_PAR_MOIS


def carbone_mensuel(vms: dict, region: str) -> float:
    """Empreinte carbone mensuelle (kg CO2) du parc de VMs dans une region.

    carbone_kg = energie_kWh * intensite_region(gCO2/kWh) / 1000

    C'est ici que la region change tout : la meme energie consommee emet
    ~12x plus en Pologne (650 gCO2/kWh) qu'en France (55 gCO2/kWh).
    """
    energie = energie_mensuelle_kwh(vms)
    intensite = data.CARBONE_REGIONS[region]["intensite_gco2_kwh"]
    return energie * intensite / 1000.0


# --- Scope 3 (carbone embarque) & decomposition ----------------------------

def carbone_scope2_mensuel(vms: dict, region: str) -> float:
    """Scope 2 : empreinte de l'electricite consommee (kg CO2/mois).

    Alias explicite de `carbone_mensuel` : on garde les deux noms pour la
    lisibilite (scope 2 = energie operationnelle).
    """
    return carbone_mensuel(vms, region)


def carbone_scope3_mensuel(vms: dict) -> float:
    """Scope 3 : empreinte de FABRICATION du materiel, amortie (kg CO2/mois).

    Pour chaque VM, on prend l'empreinte embarquee (VM_TYPES["fabrication_kg_co2"])
    et on l'amortit sur MOIS_AMORTISSEMENT (~48 mois). Ne depend ni du provider
    ni de la region : c'est l'empreinte de production du hardware, pas son usage.
    """
    vms = _vms_propres(vms)
    total = 0.0
    for taille, nb in vms.items():
        total += nb * data.VM_TYPES[taille]["fabrication_kg_co2"]
    return total / data.MOIS_AMORTISSEMENT


def carbone_decompose_mensuel(vms: dict, region: str) -> dict:
    """Decomposition scope 2 vs scope 3 et total mensuel (kg CO2).

    Point d'expertise : sur un reseau tres bas-carbone (France), le scope 3
    (fabrication) peut DEPASSER le scope 2 (electricite) — beaucoup d'analyses
    l'ignorent. Le ratio est expose pour le souligner dans l'UI.
    """
    s2 = carbone_scope2_mensuel(vms, region)
    s3 = carbone_scope3_mensuel(vms)
    total = s2 + s3
    return {
        "scope2": s2,
        "scope3": s3,
        "total": total,
        "part_scope3_pct": (s3 / total * 100) if total else 0.0,
    }


def carbone_aware_gain(vms: dict, region: str, part_flexible: float) -> dict:
    """Gain carbone (kg CO2/mois) du carbon-aware computing.

    Idee : une partie des workloads (batch, tests, ML non urgents) est FLEXIBLE
    dans le temps. En la decalant vers la fenetre horaire la plus verte de la
    region (plus de renouvelable), on reduit son intensite carbone.

    gain = scope2 * part_flexible * reduction_bas_carbone(region)

    `part_flexible` ∈ [0, 1] : fraction de la charge deplacable.
    Modele simplifie (profil jour/nuit indicatif), a assumer comme tel.
    """
    part_flexible = max(0.0, min(1.0, float(part_flexible or 0)))
    s2 = carbone_scope2_mensuel(vms, region)
    reduction = data.CARBONE_REGIONS[region]["reduction_bas_carbone"]
    gain = s2 * part_flexible * reduction
    return {
        "gain_kg": gain,
        "part_flexible": part_flexible,
        "reduction_region_pct": reduction * 100,
    }


def equivalences_carbone(kg_co2: float) -> dict:
    """Traduit des kg de CO2 en equivalents concrets (pedagogie des cartes).

    Retourne le nombre de km en voiture thermique et le nombre d'allers
    Paris-Lyon en TGV correspondant a cette empreinte.
    """
    km_voiture = kg_co2 / data.EQUIV_VOITURE_KG_CO2_PAR_KM if kg_co2 else 0.0
    trajets_train = kg_co2 / data.EQUIV_TRAIN_PARIS_LYON_KG_CO2 if kg_co2 else 0.0
    return {"km_voiture": km_voiture, "trajets_train": trajets_train}


# ===========================================================================
# 3. COMPARAISONS (providers, regions)
# ===========================================================================

def comparer_providers(infra: dict) -> dict:
    """Cout mensuel total (USD) de l'infra sur AWS, Azure et GCP.

    Le carbone ne depend pas du provider dans notre modele (meme conso, meme
    region), donc on compare ici uniquement le cout : c'est l'angle FinOps pur.
    """
    resultats = {}
    for provider in data.PROVIDERS:
        c = cout_mensuel(infra["vms"], infra["stockage_go"], provider)
        resultats[provider] = c["total"]
    return resultats


def comparer_regions(infra: dict, provider: str) -> list[dict]:
    """Cout ET carbone de l'infra dans TOUTES les regions, pour un provider.

    Le cout ne depend pas de la region dans notre modele simplifie (on ne
    modelise pas les ecarts de prix regionaux), donc le cout est constant ;
    c'est le CARBONE qui discrimine les regions. On expose quand meme le cout
    pour le tableau comparatif et on ajoute la latence qualitative pour
    illustrer le trade-off cout / carbone / performance.

    Retourne une liste de dicts, triee par carbone croissant (plus vertueux
    en premier).
    """
    cout = cout_mensuel(infra["vms"], infra["stockage_go"], provider)["total"]
    lignes = []
    for region, meta in data.CARBONE_REGIONS.items():
        lignes.append({
            "region": region,
            "intensite_gco2_kwh": meta["intensite_gco2_kwh"],
            "latence": meta["latence"],
            "cout_usd": cout,
            "carbone_kg": carbone_mensuel(infra["vms"], region),
        })
    lignes.sort(key=lambda x: x["carbone_kg"])
    return lignes


# --- Latence (proxy par distance) & analyse 4 dimensions --------------------

def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance grand-cercle (haversine) en km entre deux points."""
    from math import radians, sin, cos, asin, sqrt
    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * r * asin(sqrt(a))


def latence_region(region: str, user_base: str) -> dict:
    """Estime la latence reseau entre une region cloud et une base d'utilisateurs.

    Proxy fonde sur la distance geographique (haversine). Le RTT est approxime :
    propagation fibre ~200 000 km/s (≈ 1 ms / 100 km par sens), majoree de ~50%
    (routage, equipements) et d'un plancher fixe. Indicatif, pas une mesure.
    """
    rc = data.CARBONE_REGIONS[region]
    ub = data.USER_BASES[user_base]
    dist = _distance_km(rc["lat"], rc["lon"], ub["lat"], ub["lon"])
    rtt_ms = (dist / 100.0) * 2 * 1.5 + 5  # aller-retour, overhead, plancher
    if rtt_ms <= 20:
        qualite = "Tres faible"
    elif rtt_ms <= 60:
        qualite = "Faible"
    elif rtt_ms <= 150:
        qualite = "Elevee"
    else:
        qualite = "Tres elevee"
    return {"distance_km": dist, "rtt_ms": rtt_ms, "qualite": qualite}


def analyser_regions(infra: dict, provider: str, user_base: str,
                     donnees_sensibles: bool = False) -> list[dict]:
    """Analyse a 4 DIMENSIONS de toutes les regions : cout, carbone, latence,
    conformite.

    - cout       : cout mensuel total (constant entre regions dans notre modele).
    - carbone    : empreinte TOTALE (scope 2 + scope 3) kg CO2/mois.
    - latence    : RTT estime depuis `user_base` (proxy distance).
    - conformite : UE oui/non, juridiction, exposition au Cloud Act (tous les
                   hyperscalers etant des societes US, une region UE reste
                   techniquement exposee au Cloud Act — nuance cle de souverainete),
                   et 'acceptable' si les donnees sensibles peuvent y resider.

    Retourne une liste de dicts, non triee (l'UI choisit le tri/filtre).
    """
    cout = cout_mensuel(infra["vms"], infra["stockage_go"], provider)["total"]
    # Les 3 providers consideres (AWS/Azure/GCP) sont des societes americaines.
    provider_us = provider in ("AWS", "Azure", "GCP")
    lignes = []
    for region, meta in data.CARBONE_REGIONS.items():
        carbone = carbone_decompose_mensuel(infra["vms"], region)["total"]
        lat = latence_region(region, user_base)
        ue = meta["ue"]
        # Donnees sensibles acceptables si region UE (souverainete geographique).
        acceptable = (not donnees_sensibles) or ue
        # Exposition Cloud Act : hors UE toujours ; en UE, exposee si provider US.
        cloud_act = (not ue) or provider_us
        lignes.append({
            "region": region,
            "cout_usd": cout,
            "carbone_kg": carbone,
            "intensite_gco2_kwh": meta["intensite_gco2_kwh"],
            "rtt_ms": lat["rtt_ms"],
            "latence": lat["qualite"],
            "distance_km": lat["distance_km"],
            "ue": ue,
            "juridiction": meta["juridiction"],
            "cloud_act": cloud_act,
            "acceptable": acceptable,
        })
    return lignes


# ===========================================================================
# 4. OPTIMISATION (Mode 3)
# ===========================================================================

def optimiser(infra: dict, leviers: dict) -> dict:
    """Applique des leviers FinOps/GreenIT et renvoie AVANT vs APRES.

    `leviers` attendu :
        {
            "reserved_instances": bool,
            "right_sizing": bool,
            "extinction_nocturne": bool,
            "region_cible": str | None,   # migration bas-carbone (optionnelle)
        }

    Regles (cf. data.LEVIERS_OPTIMISATION) :
        - Les reductions de COUT s'appliquent au COMPUTE uniquement (le
          stockage n'est pas concerne par reserved/right-sizing/extinction).
          Elles se cumulent multiplicativement (ex : -40% puis -30% sur le
          reste => facteur 0.60 * 0.70).
        - Les reductions de CARBONE proviennent de la baisse de consommation
          (right-sizing, extinction). Les reserved instances ne changent pas
          la conso => 0% carbone. Elles se cumulent aussi multiplicativement.
        - La migration vers `region_cible` recalcule le carbone avec la
          nouvelle intensite (sans toucher au cout dans notre modele).

    Retourne un dict avant/apres avec les gains absolus et relatifs.
    """
    leviers = leviers or {}
    provider = infra["provider"]
    region_avant = infra["region"]
    region_cible = leviers.get("region_cible") or region_avant

    # --- Etat AVANT ---
    cout_avant = cout_mensuel(infra["vms"], infra["stockage_go"], provider)
    carbone_avant = carbone_mensuel(infra["vms"], region_avant)

    compute_avant = cout_avant["compute"]
    stockage = cout_avant["stockage"]

    # --- Facteurs cumules ---
    facteur_cout_compute = 1.0
    facteur_carbone = 1.0
    for nom, actif in (
        ("reserved_instances", leviers.get("reserved_instances")),
        ("right_sizing", leviers.get("right_sizing")),
        ("extinction_nocturne", leviers.get("extinction_nocturne")),
    ):
        if actif:
            params = data.LEVIERS_OPTIMISATION[nom]
            facteur_cout_compute *= (1 - params["reduction_cout_compute"])
            facteur_carbone *= (1 - params["reduction_carbone"])

    # --- Etat APRES ---
    compute_apres = compute_avant * facteur_cout_compute
    cout_apres_total = compute_apres + stockage

    # Carbone apres : baisse de conso (facteur) PUIS changement d'intensite region.
    intensite_avant = data.CARBONE_REGIONS[region_avant]["intensite_gco2_kwh"]
    intensite_cible = data.CARBONE_REGIONS[region_cible]["intensite_gco2_kwh"]
    carbone_apres = carbone_avant * facteur_carbone * (intensite_cible / intensite_avant)

    return {
        "cout_avant": cout_avant["total"],
        "cout_apres": cout_apres_total,
        "cout_gain_abs": cout_avant["total"] - cout_apres_total,
        "cout_gain_pct": _pct(cout_avant["total"], cout_apres_total),
        "carbone_avant": carbone_avant,
        "carbone_apres": carbone_apres,
        "carbone_gain_abs": carbone_avant - carbone_apres,
        "carbone_gain_pct": _pct(carbone_avant, carbone_apres),
        "region_avant": region_avant,
        "region_cible": region_cible,
    }


def _pct(avant: float, apres: float) -> float:
    """Reduction relative en % (positive = economie). 0 si 'avant' nul."""
    if not avant:
        return 0.0
    return (avant - apres) / avant * 100.0


# ===========================================================================
# 4b. TCO — Total Cost of Ownership sur plusieurs annees
# ===========================================================================

def tco(infra: dict, mois: int, taux_croissance: float,
        engagement: str, provider: str) -> dict:
    """Cout total de possession cumule sur `mois`, pour un scenario d'engagement.

    Un consultant raisonne en TCO, pas en cout mensuel. On integre :
      - cout compute + stockage mensuel de base (mois 0) ;
      - une remise sur le compute selon l'engagement (cf. data.ENGAGEMENTS) ;
      - un upfront paye a t0 (part de l'engagement payee d'avance) qui cree le
        point de bascule ;
      - une croissance mensuelle composee de l'usage (compute ET stockage) ;
      - un cout de sortie / reversibilite one-shot (egress du stockage final)
        pour materialiser le vendor lock-in.

    Hypotheses :
      - `taux_croissance` est un taux MENSUEL (ex. 0.02 = +2%/mois), applique en
        composition : facteur du mois m = (1 + taux)^(m-1).
      - le stockage croit au meme rythme (proxy : l'usage global augmente).

    Retour :
        {
          "engagement", "remise", "upfront",
          "mois_axis": [1..mois],
          "mensuel": [...],            # cout du mois m (hors upfront)
          "cumule": [...],            # cout cumule incluant l'upfront a t0
          "total": float,             # cumule final (hors cout de sortie)
          "cout_sortie": float,       # egress one-shot en fin de periode
          "total_avec_sortie": float,
        }
    """
    mois = max(1, int(mois))
    taux = float(taux_croissance or 0)
    base = cout_mensuel(infra["vms"], infra["stockage_go"], provider)
    eng = data.ENGAGEMENTS[engagement]
    remise = eng["remise"]

    compute0 = base["compute"] * (1 - remise)
    stockage0 = base["stockage"]
    upfront = eng["upfront_mois"] * compute0   # paye a t0

    mois_axis, mensuel, cumule = [], [], []
    cumul = upfront
    for m in range(1, mois + 1):
        facteur = (1 + taux) ** (m - 1)
        cout_m = (compute0 + stockage0) * facteur
        cumul += cout_m
        mois_axis.append(m)
        mensuel.append(cout_m)
        cumule.append(cumul)

    # Cout de sortie : egress du volume de stockage final (one-shot).
    stockage_final_go = _stockage_propre(infra["stockage_go"]) * ((1 + taux) ** (mois - 1))
    cout_sortie = stockage_final_go * data.COUT_EGRESS_USD_PAR_GO

    return {
        "engagement": engagement,
        "remise": remise,
        "upfront": upfront,
        "mois_axis": mois_axis,
        "mensuel": mensuel,
        "cumule": cumule,
        "total": cumule[-1],
        "cout_sortie": cout_sortie,
        "total_avec_sortie": cumule[-1] + cout_sortie,
    }


def break_even_mois(serie_ref: list, serie_alt: list) -> int | None:
    """Premier mois (1-indexe) ou la serie cumulee `serie_alt` passe SOUS `serie_ref`.

    Sert a trouver le point de bascule ou un engagement (alt) devient plus
    rentable que l'on-demand (ref). Renvoie None s'il n'y a pas de croisement.
    """
    for i, (a, b) in enumerate(zip(serie_ref, serie_alt), start=1):
        if b <= a:
            return i
    return None


# ===========================================================================
# 5. RECOMMANDATIONS (FinOps + GreenIT)
# ===========================================================================

def recommandations(infra: dict, region: str, provider: str) -> list[dict]:
    """Genere 2-4 recommandations chiffrees, adaptees au profil de l'infra.

    Chaque reco est un dict {"type": "FinOps"|"GreenIT", "titre": str,
    "detail": str, "gain": str}. La logique est deterministe et basee sur les
    chiffres reels de l'infra saisie (pas de conseils generiques).
    """
    recos = []
    vms = _vms_propres(infra["vms"])
    stockage_go = infra["stockage_go"]
    cout = cout_mensuel(vms, stockage_go, provider)
    carbone = carbone_mensuel(vms, region)
    nb_vms = sum(vms.values())

    # --- GreenIT : migration bas-carbone ---
    # On compare la region actuelle a la region la plus vertueuse disponible.
    region_verte = min(
        data.CARBONE_REGIONS,
        key=lambda r: data.CARBONE_REGIONS[r]["intensite_gco2_kwh"],
    )
    intensite_actuelle = data.CARBONE_REGIONS[region]["intensite_gco2_kwh"]
    intensite_verte = data.CARBONE_REGIONS[region_verte]["intensite_gco2_kwh"]
    if region != region_verte and intensite_actuelle > intensite_verte and carbone > 0:
        carbone_cible = carbone * intensite_verte / intensite_actuelle
        reduction_pct = (carbone - carbone_cible) / carbone * 100
        recos.append({
            "type": "GreenIT",
            "titre": f"Migrer vers une region bas-carbone ({region_verte})",
            "detail": (
                f"Votre region actuelle ({region}) emet {intensite_actuelle} gCO2/kWh "
                f"contre {intensite_verte} gCO2/kWh pour {region_verte}. La meme infra "
                f"y consomme la meme energie mais emet bien moins."
            ),
            "gain": (
                f"-{reduction_pct:.0f}% d'empreinte, soit "
                f"{carbone - carbone_cible:.0f} kg CO2/mois evites "
                f"({carbone:.0f} -> {carbone_cible:.0f} kg)."
            ),
        })

    # --- FinOps : reserved instances ---
    if cout["compute"] > 0:
        eco = cout["compute"] * data.LEVIERS_OPTIMISATION["reserved_instances"]["reduction_cout_compute"]
        recos.append({
            "type": "FinOps",
            "titre": "Souscrire des reserved / committed instances (1 an)",
            "detail": (
                f"Votre compute represente {cout['compute']:.0f} $/mois. Sur des "
                f"charges stables 24/7, un engagement 1 an apporte typiquement -40%."
            ),
            "gain": f"~{eco:.0f} $/mois economises, soit ~{eco * 12:.0f} $/an.",
        })

    # --- FinOps + GreenIT : extinction nocturne (si parc significatif) ---
    if nb_vms >= 2 and cout["compute"] > 0:
        eco_cout = cout["compute"] * data.LEVIERS_OPTIMISATION["extinction_nocturne"]["reduction_cout_compute"]
        eco_carb = carbone * data.LEVIERS_OPTIMISATION["extinction_nocturne"]["reduction_carbone"]
        recos.append({
            "type": "FinOps + GreenIT",
            "titre": "Eteindre les environnements non-prod hors heures ouvrees",
            "detail": (
                "Un planning d'extinction nuit + week-end sur les machines de "
                "dev/test reduit a la fois la facture et la consommation (~-30%)."
            ),
            "gain": (
                f"~{eco_cout:.0f} $/mois et ~{eco_carb:.0f} kg CO2/mois en moins "
                f"sur le compute."
            ),
        })

    # --- FinOps : right-sizing (si presence de Large) ---
    if vms.get("Large", 0) > 0:
        # Gain illustratif : -20% sur le compute des Large via redimensionnement.
        cout_large = vms["Large"] * data.VM_PRIX_HORAIRE_USD[provider]["Large"] * data.HEURES_PAR_MOIS
        eco = cout_large * data.LEVIERS_OPTIMISATION["right_sizing"]["reduction_cout_compute"]
        recos.append({
            "type": "FinOps",
            "titre": "Right-sizing des instances Large sur-dimensionnees",
            "detail": (
                f"Vous operez {vms['Large']} instance(s) Large. Si leur usage CPU/RAM "
                f"moyen est faible, un passage a une taille adaptee evite le gaspillage."
            ),
            "gain": f"~{eco:.0f} $/mois sur le perimetre Large (-20% hypothese).",
        })

    return recos


# ===========================================================================
# 6. DIAGNOSTIC CONSEIL PRIORISE (facon restitution de mission)
# ===========================================================================

def diagnostic_conseil(infra: dict, region: str, provider: str,
                       conformite: dict | None = None) -> dict:
    """Diagnostic priorise sur 3 horizons, facon recommandation de mission.

    Contrairement a `recommandations` (liste a plat), cette fonction structure
    l'analyse comme une slide de restitution de mission :
        - quick_wins   : court terme, peu risque, gain rapide ;
        - structurel   : moyen terme, engagement / migration / conformite ;
        - transformation : long terme, architecture / souverainete / lock-in.

    `conformite` (optionnel) = rapport de policies.evaluer(...), pour injecter
    les violations dans les recommandations.

    Chaque item : {"titre", "detail", "gain"} (gain chiffre quand possible).
    """
    vms = _vms_propres(infra["vms"])
    stockage_go = infra["stockage_go"]
    cout = cout_mensuel(vms, stockage_go, provider)
    carbone = carbone_decompose_mensuel(vms, region)
    nb_vms = sum(vms.values())
    conformite = conformite or {}
    violations = {v["id"]: v for v in conformite.get("violations", [])}

    quick_wins, structurel, transformation = [], [], []

    # ---------------- Quick wins (court terme) ----------------
    if "tagging" in violations:
        quick_wins.append({
            "titre": "Mettre en place le tagging (equipe / projet / mission)",
            "detail": "Sans tags, impossible d'allouer les couts (showback/chargeback) "
                      "ni de responsabiliser les equipes. C'est le prerequis FinOps n.1.",
            "gain": "Visibilite des couts ; prerequis a toute optimisation chiffree.",
        })
    if nb_vms >= 2 and cout["compute"] > 0:
        eco_cout = cout["compute"] * data.LEVIERS_OPTIMISATION["extinction_nocturne"]["reduction_cout_compute"]
        eco_carb = carbone["scope2"] * data.LEVIERS_OPTIMISATION["extinction_nocturne"]["reduction_carbone"]
        quick_wins.append({
            "titre": "Eteindre les environnements non-prod hors heures ouvrees",
            "detail": "Planning d'extinction nuit + week-end sur dev/test : levier sans "
                      "risque, reversible, active en quelques jours.",
            "gain": f"~{eco_cout:.0f} $/mois et ~{eco_carb:.0f} kg CO2/mois.",
        })
    if vms.get("Large", 0) > 0:
        cout_large = vms["Large"] * data.VM_PRIX_HORAIRE_USD[provider]["Large"] * data.HEURES_PAR_MOIS
        eco = cout_large * data.LEVIERS_OPTIMISATION["right_sizing"]["reduction_cout_compute"]
        quick_wins.append({
            "titre": "Right-sizing des instances surdimensionnees",
            "detail": f"{vms['Large']} instance(s) Large : verifier l'usage reel (CPU/RAM) "
                      "et redimensionner ce qui est sous-utilise.",
            "gain": f"~{eco:.0f} $/mois sur le perimetre Large (-20% hypothese).",
        })
    if "stockage_public" in violations or "chiffrement" in violations:
        quick_wins.append({
            "titre": "Corriger les expositions de securite immediates",
            "detail": "Stockage public et/ou chiffrement desactive : remediation prioritaire, "
                      "sans impact fonctionnel mais a fort enjeu de risque.",
            "gain": "Reduction immediate de la surface de risque (conformite).",
        })

    # ---------------- Optimisations structurelles (moyen terme) ----------------
    if cout["compute"] > 0:
        eco = cout["compute"] * data.ENGAGEMENTS["Reserved 1 an"]["remise"]
        structurel.append({
            "titre": "Engager des reserved / committed instances sur le socle stable",
            "detail": "Sur la part de compute pérenne 24/7, un engagement 1 an (voire 3 ans) "
                      "convertit du tarif on-demand en tarif remise.",
            "gain": f"~{eco:.0f} $/mois (-40%), soit ~{eco * 12:.0f} $/an sur le compute.",
        })
    region_verte = min(data.CARBONE_REGIONS,
                       key=lambda r: data.CARBONE_REGIONS[r]["intensite_gco2_kwh"])
    i_act = data.CARBONE_REGIONS[region]["intensite_gco2_kwh"]
    i_verte = data.CARBONE_REGIONS[region_verte]["intensite_gco2_kwh"]
    if region != region_verte and i_act > i_verte and carbone["scope2"] > 0:
        s2_cible = carbone["scope2"] * i_verte / i_act
        red = (carbone["scope2"] - s2_cible) / carbone["scope2"] * 100
        structurel.append({
            "titre": f"Migrer le workload vers une region bas-carbone ({region_verte})",
            "detail": f"Region actuelle {region} a {i_act} gCO2/kWh contre {i_verte} pour "
                      f"{region_verte}. Arbitrer avec la latence et la souverainete.",
            "gain": f"-{red:.0f}% de scope 2, soit ~{carbone['scope2'] - s2_cible:.0f} kg CO2/mois.",
        })
    if conformite.get("bloquantes", 0) > 0:
        structurel.append({
            "titre": "Lever les non-conformites bloquantes avant industrialisation",
            "detail": f"{conformite['bloquantes']} regle(s) bloquante(s) detectee(s). Les traiter "
                      "conditionne l'eligibilite a la plateforme self-service.",
            "gain": "Conformite reglementaire ; deblocage du provisioning automatise.",
        })

    # ---------------- Transformation (long terme) ----------------
    cout_sortie = _stockage_propre(stockage_go) * data.COUT_EGRESS_USD_PAR_GO
    transformation.append({
        "titre": "Reduire le vendor lock-in (strategie multicloud / portabilite)",
        "detail": "Standardiser sur des briques portables (conteneurs, IaC Terraform, "
                  "formats ouverts) pour preserver le pouvoir de negociation et la reversibilite. "
                  f"Cout de sortie estime actuel (egress) : ~{cout_sortie:.0f} $.",
        "gain": "Reversibilite ; levier de negociation sur les renouvellements.",
    })
    transformation.append({
        "titre": "Moderniser l'architecture (auto-scaling, serverless, conteneurs)",
        "detail": "Passer d'un socle de VMs statiques a des ressources elastiques aligne la "
                  "consommation sur l'usage reel : moins de gaspillage cout ET carbone.",
        "gain": "Elasticite ; baisse structurelle du cout au pic et de l'empreinte.",
    })
    if "souverainete" in violations:
        transformation.append({
            "titre": "Definir une strategie de souverainete des donnees",
            "detail": "Donnees sensibles hors UE : cadrer une cible (region UE, cloud de "
                      "confiance / SecNumCloud, chiffrement a cles client) avec les parties prenantes.",
            "gain": "Conformite souverainete ; reduction du risque juridique (Cloud Act).",
        })

    return {
        "quick_wins": quick_wins,
        "structurel": structurel,
        "transformation": transformation,
    }
