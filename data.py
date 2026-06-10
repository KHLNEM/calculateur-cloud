"""
data.py — Donnees de reference du Cloud Cost & Carbon Estimator
================================================================

Ce fichier centralise TOUTES les donnees de reference utilisees par l'estimateur.
Aucune donnee n'est calculee ici : ce sont des hypotheses publiques, codees en dur,
documentees avec leurs sources et leurs arrondis.

AVERTISSEMENT :
    Ceci est un POC pedagogique. Les valeurs sont des ordres de grandeur issus de
    grilles tarifaires publiques et de moyennes carbone publiques. Ce n'est PAS un
    outil de facturation reel ni un audit certifie. Les prix cloud varient en
    permanence (region, devise, remises, type de stockage exact) et l'intensite
    carbone d'un reseau electrique varie heure par heure. On retient des moyennes
    annuelles indicatives pour rester lisible et defendable.

Sources de reference (consultees comme ordres de grandeur, non contractuelles) :
    - Prix VM / stockage : grilles publiques on-demand AWS EC2, Azure VM, GCP
      Compute Engine (pages de tarification officielles des trois providers).
    - Intensite carbone electrique : moyennes annuelles type Electricity Maps /
      Ember (Global Electricity Review). Valeurs arrondies a la dizaine.
    - PUE et consommation VM : litterature GreenIT publique (rapports Uptime
      Institute pour le PUE, ordres de grandeur communement admis pour la
      conso d'une VM).
"""

# ---------------------------------------------------------------------------
# 1. TYPES DE MACHINES VIRTUELLES
# ---------------------------------------------------------------------------
# Trois tailles standard, harmonisees entre providers pour permettre une
# comparaison juste (meme nombre de vCPU / RAM cible). Les prix horaires
# on-demand (USD/heure) different legerement d'un provider a l'autre, ce qui
# reflete la realite du marche : AWS, Azure et GCP sont proches mais pas
# identiques sur des gammes equivalentes (ex. famille "general purpose").
#
# Equivalences indicatives :
#   Small  ~ 2 vCPU / 8 Go   (ex. AWS t3.large,  Azure B2ms,    GCP e2-standard-2)
#   Medium ~ 4 vCPU / 16 Go  (ex. AWS m5.xlarge,  Azure D4s_v5,  GCP e2-standard-4)
#   Large  ~ 8 vCPU / 32 Go  (ex. AWS m5.2xlarge, Azure D8s_v5,  GCP e2-standard-8)
#
# Les prix sont des ordres de grandeur on-demand region "standard" (ex. zone
# Europe/US), hors remises et hors engagement. Arrondis a 0.005 $ pres.

# "fabrication_kg_co2" = empreinte carbone EMBARQUEE (scope 3) attribuee a une VM :
# part de l'empreinte de fabrication du serveur physique (extraction, production,
# transport, fin de vie) allouee a la VM au prorata de ses vCPU. Hypothese : un
# serveur 2U embarque ~1 000-1 500 kgCO2e sur son cycle de vie ; on alloue une part
# proportionnelle a la taille. Ces valeurs sont amorties sur DUREE_VIE_SERVEUR_ANS
# (cf. plus bas) dans engine.py. Ordre de grandeur defendable, pas une ACV certifiee.
VM_TYPES = {
    "Small":  {"vcpu": 2, "ram_go": 8,  "puissance_watts": 50,  "fabrication_kg_co2": 200},
    "Medium": {"vcpu": 4, "ram_go": 16, "puissance_watts": 100, "fabrication_kg_co2": 400},
    "Large":  {"vcpu": 8, "ram_go": 32, "puissance_watts": 200, "fabrication_kg_co2": 800},
}

# Prix horaire on-demand en USD/heure, par provider et par taille.
# (Petites variations volontaires entre providers : marche reel.)
VM_PRIX_HORAIRE_USD = {
    "AWS":   {"Small": 0.096, "Medium": 0.192, "Large": 0.384},
    "Azure": {"Small": 0.100, "Medium": 0.200, "Large": 0.400},
    "GCP":   {"Small": 0.094, "Medium": 0.188, "Large": 0.376},
}

# ---------------------------------------------------------------------------
# 2. STOCKAGE
# ---------------------------------------------------------------------------
# Prix du stockage (block/objet "standard") en USD par Go et par mois.
# Ordre de grandeur ~0.02 a 0.025 $/Go/mois selon le provider et la classe.
# On retient un prix unique "standard persistant" par provider pour rester
# lisible (en realite il existe de nombreuses classes : SSD, HDD, archive...).

STOCKAGE_PRIX_GO_MOIS_USD = {
    "AWS":   0.023,   # ordre de grandeur S3 standard / EBS gp3
    "Azure": 0.021,   # ordre de grandeur Blob hot / Managed Disk standard
    "GCP":   0.020,   # ordre de grandeur Cloud Storage standard / PD
}

# ---------------------------------------------------------------------------
# 3. INTENSITE CARBONE DE L'ELECTRICITE PAR REGION
# ---------------------------------------------------------------------------
# Coeur du volet GreenIT. Intensite carbone moyenne du reseau electrique
# en grammes de CO2 equivalent par kWh (gCO2eq/kWh).
#
# Ces valeurs sont des MOYENNES ANNUELLES indicatives (type Electricity Maps /
# Ember), arrondies a la dizaine. Elles varient en realite heure par heure
# selon le mix de production. L'ecart entre une region bas-carbone (France,
# nucleaire + hydro) et une region tres carbonee (Pologne, charbon) est le
# message cle de l'outil : la MEME infra peut emettre 10x plus selon la region.
#
# On indique aussi une note qualitative de latence "depuis l'Europe de l'Ouest"
# pour rappeler le trade-off cout/carbone/performance (Mode 2).

# Champs par region :
#   intensite_gco2_kwh      : intensite carbone moyenne annuelle du reseau.
#   latence                 : note qualitative historique "depuis l'Europe de l'Ouest"
#                             (conservee pour compat ; la latence 4D est recalculee
#                             par engine via les coordonnees + base utilisateurs).
#   lat, lon                : coordonnees approximatives de la zone cloud (proxy de
#                             latence par distance geographique).
#   ue                      : la region est-elle physiquement dans l'Union europeenne ?
#   juridiction             : juridiction de rattachement des donnees (souverainete).
#   reduction_bas_carbone   : reduction d'intensite (%) atteignable en deplacant des
#                             workloads FLEXIBLES vers la fenetre horaire la plus verte
#                             (carbon-aware computing). Plus eleve la ou le mix est
#                             variable (solaire/eolien), plus faible sur un mix plat
#                             (nucleaire francais). Hypothese simplifiee jour/nuit.
CARBONE_REGIONS = {
    "France":        {"intensite_gco2_kwh": 55,  "latence": "Tres faible", "lat": 48.85, "lon": 2.35,   "ue": True,  "juridiction": "UE",        "reduction_bas_carbone": 0.10},
    "Suede":         {"intensite_gco2_kwh": 40,  "latence": "Faible",      "lat": 59.33, "lon": 18.06,  "ue": True,  "juridiction": "UE",        "reduction_bas_carbone": 0.10},
    "Allemagne":     {"intensite_gco2_kwh": 380, "latence": "Tres faible", "lat": 50.11, "lon": 8.68,   "ue": True,  "juridiction": "UE",        "reduction_bas_carbone": 0.25},
    "Irlande":       {"intensite_gco2_kwh": 300, "latence": "Faible",      "lat": 53.35, "lon": -6.26,  "ue": True,  "juridiction": "UE",        "reduction_bas_carbone": 0.30},
    "Pologne":       {"intensite_gco2_kwh": 650, "latence": "Faible",      "lat": 52.23, "lon": 21.01,  "ue": True,  "juridiction": "UE",        "reduction_bas_carbone": 0.15},
    "USA (moyenne)": {"intensite_gco2_kwh": 370, "latence": "Elevee",      "lat": 39.00, "lon": -98.00, "ue": False, "juridiction": "USA",       "reduction_bas_carbone": 0.25},
    "USA Virginie":  {"intensite_gco2_kwh": 300, "latence": "Elevee",      "lat": 37.40, "lon": -78.60, "ue": False, "juridiction": "USA",       "reduction_bas_carbone": 0.25},
    "Inde":          {"intensite_gco2_kwh": 630, "latence": "Tres elevee", "lat": 19.07, "lon": 72.87,  "ue": False, "juridiction": "Inde",      "reduction_bas_carbone": 0.30},
    "Singapour":     {"intensite_gco2_kwh": 410, "latence": "Tres elevee", "lat": 1.35,  "lon": 103.82, "ue": False, "juridiction": "Singapour", "reduction_bas_carbone": 0.15},
}

# Bases d'utilisateurs proposees pour estimer la latence (proxy par distance).
# Coordonnees approximatives du barycentre de la base d'utilisateurs.
USER_BASES = {
    "France":             {"lat": 48.85, "lon": 2.35},
    "Europe de l'Ouest":  {"lat": 50.11, "lon": 8.68},
    "Amerique du Nord":   {"lat": 39.00, "lon": -98.00},
    "Asie du Sud-Est":    {"lat": 1.35,  "lon": 103.82},
}

# ---------------------------------------------------------------------------
# 4. HYPOTHESES DE CONSOMMATION ENERGETIQUE (compute -> kWh -> CO2)
# ---------------------------------------------------------------------------
# Pour passer du compute a l'empreinte carbone, il faut estimer l'energie
# electrique consommee, puis la multiplier par l'intensite carbone de la region.
#
# Chaine de calcul (documentee, simplifiee, defendable) :
#   1) Chaque VM consomme une puissance moyenne en watts selon sa taille
#      (cf. VM_TYPES["puissance_watts"]) : Small ~50W, Medium ~100W, Large ~200W.
#      => hypothese d'une charge moyenne realiste, pas le pic max.
#   2) On applique le PUE (Power Usage Effectiveness) du datacenter, qui mesure
#      le surcout energetique de l'infra (refroidissement, pertes...). Les
#      hyperscalers annoncent ~1.1 a 1.2 ; on retient 1.2 (hypothese prudente).
#   3) Energie mensuelle (kWh) = puissance (kW) x PUE x heures_par_mois.
#      heures_par_mois = 730 (moyenne 365*24/12).
#   4) Carbone (kg CO2) = energie (kWh) x intensite (gCO2/kWh) / 1000.
#
# Limites assumees : on ne modelise pas le carbone "embarque" (fabrication des
# serveurs), ni la variation horaire du mix electrique, ni le PUE reel par site.

PUE_DATACENTER = 1.2          # Power Usage Effectiveness moyen hyperscaler
HEURES_PAR_MOIS = 730         # 365 * 24 / 12, arrondi standard

# --- Carbone embarque (scope 3) ---
# Duree de vie d'amortissement du materiel pour repartir l'empreinte de
# fabrication (VM_TYPES["fabrication_kg_co2"]) sur des mois. ~4 ans est un ordre
# de grandeur courant pour un serveur en datacenter avant remplacement.
# Point cle a defendre : sur un reseau tres bas-carbone (France), le scope 3
# (fabrication) peut DEPASSER le scope 2 (electricite). Beaucoup d'analyses
# l'oublient ; le mentionner est un signe d'expertise GreenIT.
DUREE_VIE_SERVEUR_ANS = 4
MOIS_AMORTISSEMENT = DUREE_VIE_SERVEUR_ANS * 12   # 48 mois

# ---------------------------------------------------------------------------
# 7. HYPOTHESES FINANCIERES (TCO) — engagements & reversibilite
# ---------------------------------------------------------------------------
# Engagements d'achat du compute (ordres de grandeur marche) :
#   - remise        : reduction sur le tarif compute contre engagement.
#   - upfront_mois  : part payee D'AVANCE a t0, exprimee en nombre de mois de
#                     compute deja remise. Modelise le cash-out initial et le
#                     lock-in d'un engagement "partial upfront". C'est ce qui
#                     cree un vrai POINT DE BASCULE (break-even) : l'engagement
#                     coute plus cher au depart, puis devient rentable quand les
#                     economies mensuelles ont rembourse l'avance.
# Le stockage n'est pas concerne par l'engagement (pas de reservation ici).
ENGAGEMENTS = {
    "On-demand":      {"remise": 0.00, "upfront_mois": 0},
    "Reserved 1 an":  {"remise": 0.40, "upfront_mois": 3},
    "Reserved 3 ans": {"remise": 0.60, "upfront_mois": 6},
}

# Cout de sortie / reversibilite : pour materialiser le risque de vendor lock-in,
# on estime un cout one-shot d'extraction des donnees (egress) en fin de vie.
# Les hyperscalers facturent l'egress ~0.08-0.12 $/Go ; on retient un ordre de
# grandeur. C'est un argument cle des missions Sourcing / MultiCloud.
COUT_EGRESS_USD_PAR_GO = 0.09

# ---------------------------------------------------------------------------
# 8. GOUVERNANCE / GUARDRAILS — defauts du moteur de policies
# ---------------------------------------------------------------------------
# Tailles considerees "surdimensionnees" : leur usage doit etre justifie
# (controle FinOps anti-gaspillage sur une plateforme self-service).
TAILLES_SURDIMENSIONNEES = ["Large"]

# Regions autorisees par defaut (souverainete) : par defaut, on restreint a l'UE.
# L'utilisateur peut elargir dans l'app.
REGIONS_AUTORISEES_DEFAUT = [r for r, m in CARBONE_REGIONS.items() if m["ue"]]

# Budget mensuel plafond par defaut (USD) — surchargeable dans l'app.
BUDGET_PLAFOND_DEFAUT_USD = 2000

# ---------------------------------------------------------------------------
# 5. LEVIERS D'OPTIMISATION (FinOps / GreenIT) — Mode 3
# ---------------------------------------------------------------------------
# Facteurs de reduction indicatifs appliques par le simulateur d'optimisation.
# Ce sont des ordres de grandeur courants en mission FinOps/GreenIT.
#
#   - reserved_instances : engagement 1 an => ~ -40% sur le cout du compute.
#   - right_sizing       : suppression du sur-dimensionnement => ~ -20% compute.
#   - extinction_nocturne: arret des machines non-prod la nuit/week-end
#                          => ~ -30% sur les heures (cout ET carbone du compute).
#   - migration bas-carbone : pas un facteur fixe ; on recalcule le carbone
#                             avec l'intensite de la region cible (cf. engine).

LEVIERS_OPTIMISATION = {
    "reserved_instances":  {"reduction_cout_compute": 0.40, "reduction_carbone": 0.00},
    "right_sizing":        {"reduction_cout_compute": 0.20, "reduction_carbone": 0.20},
    "extinction_nocturne": {"reduction_cout_compute": 0.30, "reduction_carbone": 0.30},
}

# ---------------------------------------------------------------------------
# 6. EQUIVALENCES CARBONE CONCRETES (pour la pedagogie des cartes en-tete)
# ---------------------------------------------------------------------------
# Pour rendre les kg de CO2 parlants, on les traduit en equivalents concrets.
# Facteurs d'emission indicatifs (ordres de grandeur publics ADEME / moyennes) :
#   - Voiture thermique moyenne : ~0.12 kg CO2 / km parcouru.
#   - Train Paris-Lyon (aller, ~2h, TGV) : ~0.5 kg CO2 / passager (tres bas-carbone).
# Ces equivalences servent uniquement a illustrer l'ordre de grandeur.

EQUIV_VOITURE_KG_CO2_PAR_KM = 0.12
EQUIV_TRAIN_PARIS_LYON_KG_CO2 = 0.5

# Liste des providers et tailles, exposee pour l'UI (evite de les redefinir ailleurs).
PROVIDERS = ["AWS", "Azure", "GCP"]
TAILLES_VM = ["Small", "Medium", "Large"]

# ---------------------------------------------------------------------------
# 9. SOURCES & METHODOLOGIE — tracabilite de chaque hypothese
# ---------------------------------------------------------------------------
# Table de tracabilite "niveau cabinet" : chaque chiffre du modele est rattache
# a une hypothese explicite et a une source publique nommee. Centralisee ici
# pour etre affichee a l'identique dans l'app (expander) et dans le PDF.
# Objectif : pouvoir justifier l'origine de TOUTE valeur affichee.
# Sources publiques, consultees comme ordres de grandeur (non contractuelles).
SOURCES = [
    {"poste": "Prix compute (VM on-demand)",
     "hypothese": "0,094–0,40 $/h selon taille/provider (familles general purpose)",
     "source": "Grilles publiques AWS EC2 · Azure Virtual Machines · GCP Compute Engine"},
    {"poste": "Prix stockage",
     "hypothese": "0,020–0,023 $/Go/mois (classe standard persistante)",
     "source": "AWS S3/EBS gp3 · Azure Blob hot/Managed Disk · GCP Cloud Storage/PD"},
    {"poste": "Intensite carbone reseau (scope 2)",
     "hypothese": "Moyennes annuelles 40–650 gCO2eq/kWh selon le mix electrique",
     "source": "Electricity Maps · Ember — Global Electricity Review"},
    {"poste": "Cadre scopes 2 / 3",
     "hypothese": "Comptabilite carbone separant electricite (S2) et fabrication (S3)",
     "source": "GHG Protocol — Corporate Standard & Scope 3"},
    {"poste": "Carbone embarque serveur (scope 3)",
     "hypothese": "~1 000–1 500 kgCO2e/serveur, alloue au prorata vCPU, amorti 4 ans",
     "source": "Boavizta (datasets ACV) · ADEME Base Empreinte · PCF constructeurs (Dell/HPE)"},
    {"poste": "PUE datacenter",
     "hypothese": "1,2 (efficacite hyperscaler)",
     "source": "Uptime Institute — Global Data Center Survey"},
    {"poste": "Carbon-aware computing",
     "hypothese": "Decalage des charges flexibles vers les fenetres bas-carbone (-10 a -30%)",
     "source": "Google carbon-intelligent computing · Microsoft carbon-aware · Electricity Maps"},
    {"poste": "Latence (proxy)",
     "hypothese": "Distance haversine, propagation fibre ~200 000 km/s + overhead routage",
     "source": "Modele geometrique indicatif (pas une mesure reseau reelle)"},
    {"poste": "Engagements / remises",
     "hypothese": "Reserved 1 an -40% · 3 ans -60% · partial upfront a t0",
     "source": "Ordres de grandeur AWS Reserved/Savings Plans · Azure Reservations · GCP CUD"},
    {"poste": "Cout de sortie (egress)",
     "hypothese": "0,09 $/Go (sortie internet, fourchette marche 0,08–0,12)",
     "source": "Grilles egress publiques AWS · Azure · GCP"},
    {"poste": "Equivalences carbone",
     "hypothese": "Voiture thermique 0,12 kgCO2/km · TGV Paris-Lyon ~0,5 kg/passager",
     "source": "ADEME — Base Empreinte / Impact CO2"},
    {"poste": "Souverainete / Cloud Act",
     "hypothese": "Hyperscalers = societes US -> exposition extraterritoriale meme en region UE",
     "source": "US CLOUD Act (2018) · cadre RGPD · SecNumCloud (ANSSI)"},
]
