# Cloud Cost & Carbon Estimator

Outil de cadrage **FinOps + GreenIT** d'une plateforme cloud : estimation coût/carbone,
gouvernance (guardrails), projection TCO, analyse multi-dimension des régions, diagnostic
priorisé et export d'un livrable PDF.

> POC pédagogique. Données et hypothèses publiques (ordres de grandeur), traçées dans
> l'onglet « Synthèse & export » → table *Sources & méthodologie*. Ni outil de facturation
> réel ni audit certifié.

## Fonctionnalités

- **Estimation** coût mensuel (compute + stockage) et empreinte carbone, comparaison des 3 hyperscalers.
- **Carbone scope 2 + scope 3** : électricité consommée + fabrication du matériel amortie, et levier carbon-aware.
- **Régions (4D)** : arbitrage coût / carbone / latence / souveraineté (UE, Cloud Act).
- **Optimisation** : simulateur de leviers FinOps/GreenIT (reserved, right-sizing, extinction, migration).
- **TCO** : projection multi-années avec engagement, croissance, point de bascule et coût de sortie (egress).
- **Gouvernance** : moteur de policies (Policy-as-Code) — score de conformité, violations, remédiations.
- **Diagnostic conseil** : recommandations priorisées sur 3 horizons (quick wins / structurel / transformation).
- **Export PDF** : one-pager « niveau cabinet » généré en mémoire.

## Architecture

| Fichier | Rôle |
|---|---|
| `app.py` | Interface Streamlit (7 onglets) |
| `engine.py` | Moteur de calcul (pur, déterministe, testable) |
| `data.py` | Données de référence et hypothèses sourcées |
| `policies.py` | Moteur de gouvernance / guardrails |
| `pdf_report.py` | Génération du livrable PDF (découplé de Streamlit) |

## Lancer en local

```bash
pip install -r requirements.txt
streamlit run app.py
```

L'application s'ouvre sur http://localhost:8501.
