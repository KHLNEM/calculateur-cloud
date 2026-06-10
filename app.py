"""
app.py — Interface Streamlit du Cloud Cost & Carbon Estimator
=============================================================

Outil FinOps + GreenIT enrichi "facon consultant" : estimation cout/carbone,
gouvernance (guardrails), TCO 36 mois, analyse 4D des regions, diagnostic
priorise et export d'un livrable PDF.

Charte : sobre / niveau cabinet (fond blanc, texte bleu nuit, accent magenta
signature avec parcimonie ; scores vert / ambre / rouge desatures).

Lancement :  streamlit run app.py
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data
import engine
import policies
import pdf_report

# ===========================================================================
# THEME / CHARTE GRAPHIQUE
# ===========================================================================
COULEURS = {
    "encre":      "#1B2A4A",
    "ardoise":    "#5A6B82",
    "magenta":    "#E6007E",
    "magenta_bg": "#FBE6F1",
    "fond":       "#FFFFFF",
    "fond_doux":  "#F7F8FA",
    "ligne":      "#E6E9EF",
    "vert":       "#2E7D5B",
    "ambre":      "#C77F2A",
    "rouge":      "#B23A3A",
    "aws":        "#1B2A4A",
    "azure":      "#3E5C89",
    "gcp":        "#7B8CA6",
}

st.set_page_config(
    page_title="Cloud Cost & Carbon Estimator",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    html, body, [class*="css"] {{ font-family: 'Inter', -apple-system, sans-serif; color: {COULEURS['encre']}; }}
    .stApp {{ background-color: {COULEURS['fond']}; }}

    .cce-titre {{ font-size: 2.0rem; font-weight: 700; color: {COULEURS['encre']}; letter-spacing: -0.5px; margin-bottom: 0.1rem; }}
    .cce-titre .accent {{ color: {COULEURS['magenta']}; }}
    .cce-soustitre {{ font-size: 1.0rem; color: {COULEURS['ardoise']}; font-weight: 400; margin: 0 0 0.4rem 0; }}
    .cce-filet {{ height: 3px; width: 60px; background: {COULEURS['magenta']}; border: none; margin: 0.2rem 0 1.0rem 0; }}

    .cce-card {{ background: {COULEURS['fond_doux']}; border: 1px solid {COULEURS['ligne']}; border-left: 3px solid {COULEURS['magenta']}; border-radius: 8px; padding: 1.1rem 1.2rem; height: 100%; }}
    .cce-card .label {{ font-size: 0.78rem; font-weight: 600; color: {COULEURS['ardoise']}; text-transform: uppercase; letter-spacing: 0.6px; margin-bottom: 0.35rem; }}
    .cce-card .valeur {{ font-size: 1.7rem; font-weight: 700; color: {COULEURS['encre']}; line-height: 1.1; }}
    .cce-card .sous {{ font-size: 0.82rem; color: {COULEURS['ardoise']}; margin-top: 0.3rem; }}

    .cce-section {{ font-size: 1.15rem; font-weight: 600; color: {COULEURS['encre']}; margin: 1.4rem 0 0.2rem 0; }}
    .cce-section-desc {{ font-size: 0.9rem; color: {COULEURS['ardoise']}; margin-bottom: 0.8rem; }}

    .cce-reco {{ background: {COULEURS['fond']}; border: 1px solid {COULEURS['ligne']}; border-radius: 8px; padding: 0.9rem 1.1rem; margin-bottom: 0.7rem; }}
    .cce-reco .tag {{ display: inline-block; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; padding: 2px 8px; border-radius: 4px; margin-bottom: 0.5rem; background: {COULEURS['magenta_bg']}; color: {COULEURS['magenta']}; }}
    .cce-reco .titre {{ font-weight: 600; color: {COULEURS['encre']}; font-size: 0.98rem; }}
    .cce-reco .detail {{ color: {COULEURS['ardoise']}; font-size: 0.88rem; margin-top: 0.3rem; }}
    .cce-reco .gain {{ color: {COULEURS['vert']}; font-weight: 600; font-size: 0.9rem; margin-top: 0.4rem; }}

    .cce-badge {{ display: inline-block; padding: 3px 10px; border-radius: 5px; font-weight: 700; font-size: 0.82rem; color: #fff; }}
    .cce-pol {{ font-size: 0.9rem; padding: 0.45rem 0.2rem; border-bottom: 1px solid {COULEURS['ligne']}; }}
    .cce-pol .sev {{ font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.4px; padding: 1px 6px; border-radius: 4px; margin-left: 6px; }}

    .cce-footer {{ font-size: 0.78rem; color: {COULEURS['ardoise']}; line-height: 1.5; border-top: 1px solid {COULEURS['ligne']}; padding-top: 0.9rem; margin-top: 2.0rem; }}

    section[data-testid="stSidebar"] {{ background: {COULEURS['fond_doux']}; }}
    section[data-testid="stSidebar"] .cce-side-brand {{ font-size: 1.1rem; font-weight: 700; color: {COULEURS['encre']}; }}
    section[data-testid="stSidebar"] .cce-side-brand .accent {{ color: {COULEURS['magenta']}; }}
    button[data-testid="stTab"] {{ font-weight: 600; }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ===========================================================================
# HELPERS UI
# ===========================================================================

def couleur_carbone(intensite: float) -> str:
    if intensite <= 100:
        return COULEURS["vert"]
    if intensite <= 400:
        return COULEURS["ambre"]
    return COULEURS["rouge"]


def couleur_score(score: float) -> str:
    if score >= 80:
        return COULEURS["vert"]
    if score >= 50:
        return COULEURS["ambre"]
    return COULEURS["rouge"]


def couleur_severite(sev: str) -> str:
    return COULEURS["rouge"] if sev == "Bloquante" else COULEURS["ambre"]


def carte(label: str, valeur: str, sous: str = "") -> str:
    return (f"<div class='cce-card'><div class='label'>{label}</div>"
            f"<div class='valeur'>{valeur}</div><div class='sous'>{sous}</div></div>")


def style_fig(fig: go.Figure, hauteur: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        font=dict(family="Inter, sans-serif", color=COULEURS["encre"], size=13),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=40, b=10), height=hauteur, showlegend=False,
    )
    fig.update_xaxes(gridcolor=COULEURS["ligne"], zeroline=False)
    fig.update_yaxes(gridcolor=COULEURS["ligne"], zeroline=False)
    return fig


def fmt_usd(x: float) -> str:
    return f"{x:,.0f} $".replace(",", " ")


def fmt_kg(x: float) -> str:
    return f"{x:,.0f} kg".replace(",", " ")


def bloc_reco(r: dict):
    st.markdown(
        f"<div class='cce-reco'><span class='tag'>{r.get('type','Conseil')}</span>"
        f"<div class='titre'>{r['titre']}</div>"
        f"<div class='detail'>{r['detail']}</div>"
        f"<div class='gain'>{r['gain']}</div></div>",
        unsafe_allow_html=True)


# ===========================================================================
# SIDEBAR — Navigation + configuration + contexte de gouvernance
# ===========================================================================
with st.sidebar:
    st.markdown(
        "<div class='cce-side-brand'>Cloud <span class='accent'>Cost &amp; Carbon</span></div>",
        unsafe_allow_html=True)
    st.caption("Estimateur FinOps + GreenIT — outil de cadrage")
    st.divider()

    st.markdown("**Configuration de l'infrastructure**")
    nb_small = st.number_input("VMs Small (2 vCPU / 8 Go)", min_value=0, value=2, step=1)
    nb_medium = st.number_input("VMs Medium (4 vCPU / 16 Go)", min_value=0, value=3, step=1)
    nb_large = st.number_input("VMs Large (8 vCPU / 32 Go)", min_value=0, value=1, step=1)
    stockage_go = st.number_input("Stockage (Go)", min_value=0, value=500, step=50)
    region = st.selectbox("Region", list(data.CARBONE_REGIONS.keys()), index=0)
    provider = st.selectbox("Provider principal", data.PROVIDERS, index=0)

    with st.expander("Gouvernance & contexte", expanded=False):
        tag_equipe = st.text_input("Tag equipe", value="Equipe-Infra")
        tag_projet = st.text_input("Tag projet", value="POC-Estimator")
        tag_mission = st.text_input("Tag mission", value="M-2026-001")
        chiffrement_actif = st.checkbox("Chiffrement au repos active", value=True)
        stockage_public = st.checkbox("Stockage expose publiquement", value=False)
        donnees_sensibles = st.checkbox("Donnees sensibles", value=False)
        justif_large = st.checkbox("Instances Large justifiees", value=False)
        budget_max = st.number_input("Budget plafond ($/mois)", min_value=0,
                                     value=data.BUDGET_PLAFOND_DEFAUT_USD, step=100)
        regions_autorisees = st.multiselect(
            "Regions autorisees (souverainete)",
            list(data.CARBONE_REGIONS.keys()),
            default=data.REGIONS_AUTORISEES_DEFAUT)

    with st.expander("Latence & carbon-aware", expanded=False):
        user_base = st.selectbox("Base d'utilisateurs (latence)", list(data.USER_BASES.keys()), index=0)
        part_flexible = st.slider("Part de workload flexible (carbon-aware)", 0, 100, 20,
                                  help="Fraction de charge deplacable vers les heures bas-carbone.") / 100.0

    st.caption(f"Hypotheses : PUE {data.PUE_DATACENTER} · {data.HEURES_PAR_MOIS} h/mois · "
               f"materiel amorti {data.DUREE_VIE_SERVEUR_ANS} ans · prix on-demand.")

# Objet infra partage
infra = {
    "vms": {"Small": nb_small, "Medium": nb_medium, "Large": nb_large},
    "stockage_go": stockage_go, "region": region, "provider": provider,
}
nb_vms_total = nb_small + nb_medium + nb_large

# Calculs partages (une fois)
cout = engine.cout_mensuel(infra["vms"], infra["stockage_go"], provider)
carbone = engine.carbone_decompose_mensuel(infra["vms"], region)
contexte_gouv = {
    "infra": infra, "cout_total": cout["total"],
    "tags": {"equipe": tag_equipe, "projet": tag_projet, "mission": tag_mission},
    "stockage_public": stockage_public, "chiffrement_actif": chiffrement_actif,
    "regions_autorisees": regions_autorisees, "budget_max": budget_max,
    "donnees_sensibles": donnees_sensibles, "justification_surdimensionnement": justif_large,
}
conformite = policies.evaluer(contexte_gouv)


# ===========================================================================
# EN-TETE
# ===========================================================================
st.markdown("<div class='cce-titre'>Cloud Cost &amp; Carbon <span class='accent'>Estimator</span></div>",
            unsafe_allow_html=True)
st.markdown("<div class='cce-soustitre'>Cadrage FinOps + GreenIT d'une plateforme cloud : cout, carbone, "
            "gouvernance, TCO et trajectoire d'optimisation.</div>", unsafe_allow_html=True)
st.markdown("<hr class='cce-filet'>", unsafe_allow_html=True)

if nb_vms_total == 0 and stockage_go == 0:
    st.info("Renseignez au moins une VM ou du stockage dans la barre laterale pour lancer l'analyse.")
    st.stop()

tab_estim, tab_reg, tab_opt, tab_tco, tab_gouv, tab_diag, tab_synth = st.tabs([
    "Estimation", "Regions (4D)", "Optimisation", "TCO 36 mois",
    "Gouvernance", "Diagnostic conseil", "Synthese & export",
])


# ===========================================================================
# ONGLET — ESTIMATION
# ===========================================================================
with tab_estim:
    energie = engine.energie_mensuelle_kwh(infra["vms"])
    equiv = engine.equivalences_carbone(carbone["total"])
    intensite = data.CARBONE_REGIONS[region]["intensite_gco2_kwh"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(carte("Cout mensuel estime", fmt_usd(cout["total"]),
                          f"Compute {fmt_usd(cout['compute'])} · Stockage {fmt_usd(cout['stockage'])}"),
                    unsafe_allow_html=True)
    with c2:
        st.markdown(carte("Empreinte carbone totale", fmt_kg(carbone["total"]) + " CO2/mois",
                          f"Scope 2 {carbone['scope2']:.0f} + Scope 3 {carbone['scope3']:.0f} kg"),
                    unsafe_allow_html=True)
    with c3:
        st.markdown(carte("Equivalent voiture", f"{equiv['km_voiture']:,.0f} km".replace(",", " "),
                          "en voiture thermique / mois"), unsafe_allow_html=True)
    with c4:
        st.markdown(carte("Energie consommee", f"{energie:,.0f} kWh".replace(",", " "),
                          f"PUE {data.PUE_DATACENTER} · {nb_vms_total} VM(s)"), unsafe_allow_html=True)

    # Comparaison providers
    st.markdown("<div class='cce-section'>Comparaison du cout par provider</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Meme infrastructure, on-demand sur les trois hyperscalers.</div>",
                unsafe_allow_html=True)
    comp = engine.comparer_providers(infra)
    colg, cold = st.columns([3, 2])
    with colg:
        fig = go.Figure(go.Bar(x=list(comp.keys()), y=list(comp.values()),
                               marker_color=[COULEURS["aws"], COULEURS["azure"], COULEURS["gcp"]],
                               text=[fmt_usd(v) for v in comp.values()], textposition="outside"))
        fig.update_yaxes(title="USD / mois")
        st.plotly_chart(style_fig(fig), width="stretch")
    with cold:
        moins_cher = min(comp, key=comp.get)
        ecart = max(comp.values()) - min(comp.values())
        st.markdown(carte("Provider le moins cher", moins_cher,
                          f"Ecart max {fmt_usd(ecart)}/mois"), unsafe_allow_html=True)
        st.caption("Sur des gammes equivalentes, les ecarts on-demand restent faibles : "
                   "l'arbitrage se joue sur les remises, l'ecosysteme et la region.")

    # Decomposition carbone scope 2 / scope 3
    st.markdown("<div class='cce-section'>Decomposition carbone : scope 2 vs scope 3</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Scope 2 = electricite consommee ; scope 3 = fabrication du "
                "materiel amortie. Sur un reseau tres bas-carbone, le scope 3 peut dominer.</div>",
                unsafe_allow_html=True)
    colg, cold = st.columns([3, 2])
    with colg:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=["Empreinte mensuelle"], y=[carbone["scope2"]], name="Scope 2",
                             marker_color=COULEURS["azure"], text=[f"{carbone['scope2']:.0f} kg"],
                             textposition="inside"))
        fig.add_trace(go.Bar(x=["Empreinte mensuelle"], y=[carbone["scope3"]], name="Scope 3",
                             marker_color=COULEURS["ardoise"], text=[f"{carbone['scope3']:.0f} kg"],
                             textposition="inside"))
        fig.update_layout(barmode="stack", showlegend=True, legend=dict(orientation="h", y=1.12))
        fig.update_yaxes(title="kg CO2 / mois")
        st.plotly_chart(style_fig(fig, 320), width="stretch")
    with cold:
        st.markdown(carte("Part du scope 3 (fabrication)", f"{carbone['part_scope3_pct']:.0f} %",
                          "souvent oublie des analyses carbone"), unsafe_allow_html=True)
        # Carbon-aware encart
        ca = engine.carbone_aware_gain(infra["vms"], region, part_flexible)
        if part_flexible > 0 and ca["gain_kg"] > 0:
            st.markdown(carte("Gain carbon-aware", f"-{ca['gain_kg']:.0f} kg CO2/mois",
                              f"{int(part_flexible*100)}% de charge deplacee · -{ca['reduction_region_pct']:.0f}% sur la fenetre verte"),
                        unsafe_allow_html=True)
        else:
            st.caption("Activez une part de workload flexible (sidebar) pour estimer le gain "
                       "carbon-aware : decaler les charges non urgentes vers les heures bas-carbone.")

    # Carbone par region
    st.markdown("<div class='cce-section'>Empreinte (totale) selon la region</div>", unsafe_allow_html=True)
    regions_data = engine.analyser_regions(infra, provider, user_base, donnees_sensibles)
    regions_data_tri = sorted(regions_data, key=lambda r: r["carbone_kg"])
    noms = [r["region"] for r in regions_data_tri]
    carbs = [r["carbone_kg"] for r in regions_data_tri]
    couleurs_barres = [couleur_carbone(r["intensite_gco2_kwh"]) for r in regions_data_tri]
    fig2 = go.Figure(go.Bar(x=noms, y=carbs, marker_color=couleurs_barres,
                            text=[fmt_kg(v) for v in carbs], textposition="outside"))
    fig2.update_yaxes(title="kg CO2 / mois (scope 2 + 3)")
    st.plotly_chart(style_fig(fig2, 380), width="stretch")

    # Recommandations
    st.markdown("<div class='cce-section'>Lecture FinOps + GreenIT</div>", unsafe_allow_html=True)
    for r in engine.recommandations(infra, region, provider):
        bloc_reco(r)


# ===========================================================================
# ONGLET — REGIONS (4D)
# ===========================================================================
with tab_reg:
    st.markdown("<div class='cce-section'>Analyse multi-dimension des regions</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Quatre dimensions de decision : cout, carbone (scope 2+3), "
                "latence (depuis votre base d'utilisateurs) et conformite / souverainete. "
                "Une region verte et pas chere mais hors UE peut etre inacceptable pour des donnees sensibles.</div>",
                unsafe_allow_html=True)

    rd = engine.analyser_regions(infra, provider, user_base, donnees_sensibles)

    # Scatter latence vs carbone, colore par acceptabilite
    fig = go.Figure()
    for acc, coul, nom in [(True, COULEURS["vert"], "Acceptable"), (False, COULEURS["rouge"], "Non conforme")]:
        pts = [r for r in rd if r["acceptable"] == acc]
        if pts:
            fig.add_trace(go.Scatter(
                x=[p["rtt_ms"] for p in pts], y=[p["carbone_kg"] for p in pts],
                mode="markers+text", text=[p["region"] for p in pts], textposition="top center",
                marker=dict(size=13, color=coul), name=nom,
                customdata=[[p["juridiction"], fmt_usd(p["cout_usd"])] for p in pts],
                hovertemplate="%{text}<br>%{y:.0f} kg CO2/mois<br>RTT ~%{x:.0f} ms"
                              "<br>Juridiction %{customdata[0]} · %{customdata[1]}<extra></extra>"))
    fig.update_xaxes(title=f"Latence estimee depuis « {user_base} » (ms, proxy)")
    fig.update_yaxes(title="Carbone kg CO2 / mois (scope 2+3)")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12))
    fig.add_annotation(text="↙ ideal : faible latence & bas-carbone", showarrow=False,
                       xref="paper", yref="paper", x=0.02, y=0.04,
                       font=dict(color=COULEURS["ardoise"], size=11))
    st.plotly_chart(style_fig(fig, 440), width="stretch")

    # Tableau 4D
    df = pd.DataFrame([{
        "Region": r["region"], "Cout ($/mois)": r["cout_usd"], "Carbone (kg/mois)": r["carbone_kg"],
        "Latence": f"{r['latence']} (~{r['rtt_ms']:.0f} ms)", "UE": "Oui" if r["ue"] else "Non",
        "Juridiction": r["juridiction"], "Cloud Act": "Expose" if r["cloud_act"] else "Non",
        "Donnees sensibles": "OK" if r["acceptable"] else "Refuse",
    } for r in sorted(rd, key=lambda x: (not x["acceptable"], x["carbone_kg"]))])

    def _surligne_acc(row):
        ok = row["Donnees sensibles"] == "OK"
        coul = COULEURS["vert"] if ok else COULEURS["rouge"]
        return [f"background-color: {coul}14;"] * len(row)

    st.dataframe(
        df.style.apply(_surligne_acc, axis=1).format(
            {"Cout ($/mois)": "{:.0f}", "Carbone (kg/mois)": "{:.1f}"}),
        width="stretch", hide_index=True)
    st.caption("Le cout est constant entre regions : ce modele ne simule pas les ecarts de prix "
               "regionaux (souvent quelques %). L'arbitrage entre regions se joue donc ici sur le "
               "carbone, la latence et la souverainete — pas sur le cout.")
    if donnees_sensibles:
        st.caption("Filtre souverainete actif : les regions hors UE sont marquees « Refuse » pour des donnees sensibles, "
                   "meme si elles sont moins cheres ou moins carbonees. Nuance : avec un hyperscaler US, "
                   "une region UE reste exposee au Cloud Act.")


# ===========================================================================
# ONGLET — OPTIMISATION
# ===========================================================================
with tab_opt:
    st.markdown("<div class='cce-section'>Simulateur de leviers FinOps / GreenIT</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Activez des leviers et mesurez l'impact AVANT / APRES.</div>",
                unsafe_allow_html=True)
    cga, cgb, cgc = st.columns(3)
    with cga:
        l_reserved = st.checkbox("Reserved instances (-40% compute)", value=True)
    with cgb:
        l_rightsizing = st.checkbox("Right-sizing (-20% compute & carbone)", value=False)
    with cgc:
        l_extinction = st.checkbox("Extinction nocturne (-30% compute & carbone)", value=True)
    region_cible = st.selectbox("Migration vers une region bas-carbone (optionnel)",
                                ["(aucune migration)"] + list(data.CARBONE_REGIONS.keys()), index=0)
    region_cible = None if region_cible == "(aucune migration)" else region_cible
    res = engine.optimiser(infra, {"reserved_instances": l_reserved, "right_sizing": l_rightsizing,
                                   "extinction_nocturne": l_extinction, "region_cible": region_cible})

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(carte("Cout avant", fmt_usd(res["cout_avant"]), "par mois"), unsafe_allow_html=True)
    with c2:
        st.markdown(carte("Cout apres", fmt_usd(res["cout_apres"]),
                          f"-{res['cout_gain_pct']:.0f}% · {fmt_usd(res['cout_gain_abs'])}/mois"),
                    unsafe_allow_html=True)
    with c3:
        st.markdown(carte("Carbone scope 2 avant", fmt_kg(res["carbone_avant"]) + " CO2",
                          f"region {res['region_avant']}"), unsafe_allow_html=True)
    with c4:
        sous_c = f"-{res['carbone_gain_pct']:.0f}% · {fmt_kg(res['carbone_gain_abs'])} evites"
        if res["region_cible"] != res["region_avant"]:
            sous_c += f" · vers {res['region_cible']}"
        st.markdown(carte("Carbone scope 2 apres", fmt_kg(res["carbone_apres"]) + " CO2", sous_c), unsafe_allow_html=True)

    colg, cold = st.columns(2)
    with colg:
        fig = go.Figure(go.Bar(x=["Avant", "Apres"], y=[res["cout_avant"], res["cout_apres"]],
                               marker_color=[COULEURS["ardoise"], COULEURS["magenta"]],
                               text=[fmt_usd(res["cout_avant"]), fmt_usd(res["cout_apres"])], textposition="outside"))
        fig.update_yaxes(title="USD / mois")
        fig.update_layout(title="Cout")
        st.plotly_chart(style_fig(fig, 340), width="stretch")
    with cold:
        fig = go.Figure(go.Bar(x=["Avant", "Apres"], y=[res["carbone_avant"], res["carbone_apres"]],
                               marker_color=[COULEURS["ardoise"], COULEURS["vert"]],
                               text=[fmt_kg(res["carbone_avant"]), fmt_kg(res["carbone_apres"])], textposition="outside"))
        fig.update_yaxes(title="kg CO2 / mois")
        fig.update_layout(title="Carbone (scope 2)")
        st.plotly_chart(style_fig(fig, 340), width="stretch")
    st.caption(f"Synthese annuelle : ~{fmt_usd(res['cout_gain_abs']*12)}/an et "
               f"~{fmt_kg(res['carbone_gain_abs']*12)} CO2 evites/an. "
               "Ces leviers d'exploitation agissent sur le scope 2 (electricite consommee) ; "
               "le scope 3 (fabrication du materiel) n'est pas affecte et reste constant. "
               "Une migration de region modifie le carbone mais pas le cout dans ce modele "
               "(pas d'ecart de prix regional simule).")


# ===========================================================================
# ONGLET — TCO 36 MOIS
# ===========================================================================
with tab_tco:
    st.markdown("<div class='cce-section'>Total Cost of Ownership (projection)</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Cout cumule selon le mode d'engagement, avec croissance de "
                "l'usage et cout de sortie (reversibilite). Le point de bascule indique quand l'engagement "
                "devient rentable face a l'on-demand.</div>", unsafe_allow_html=True)
    cc1, cc2 = st.columns(2)
    with cc1:
        horizon = st.slider("Horizon (mois)", 12, 60, 36, step=6)
    with cc2:
        croissance = st.slider("Croissance mensuelle de l'usage (%)", 0.0, 5.0, 2.0, step=0.5) / 100.0

    scenarios = {k: engine.tco(infra, horizon, croissance, k, provider) for k in data.ENGAGEMENTS}
    od = scenarios["On-demand"]
    couleurs_scn = {"On-demand": COULEURS["rouge"], "Reserved 1 an": COULEURS["ambre"],
                    "Reserved 3 ans": COULEURS["vert"]}
    fig = go.Figure()
    for nom, scn in scenarios.items():
        fig.add_trace(go.Scatter(x=scn["mois_axis"], y=scn["cumule"], mode="lines", name=nom,
                                 line=dict(color=couleurs_scn[nom], width=2.5)))
    # Points de bascule
    for nom in ("Reserved 1 an", "Reserved 3 ans"):
        be = engine.break_even_mois(od["cumule"], scenarios[nom]["cumule"])
        if be:
            fig.add_vline(x=be, line=dict(color=couleurs_scn[nom], width=1, dash="dot"))
    fig.update_xaxes(title="Mois")
    fig.update_yaxes(title="Cout cumule (USD)")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12))
    st.plotly_chart(style_fig(fig, 420), width="stretch")

    c1, c2, c3 = st.columns(3)
    be1 = engine.break_even_mois(od["cumule"], scenarios["Reserved 1 an"]["cumule"])
    be3 = engine.break_even_mois(od["cumule"], scenarios["Reserved 3 ans"]["cumule"])
    with c1:
        eco = od["total"] - scenarios["Reserved 1 an"]["total"]
        st.markdown(carte("Reserved 1 an", fmt_usd(scenarios["Reserved 1 an"]["total"]),
                          f"vs on-demand : -{fmt_usd(eco)} · bascule mois {be1 or '—'}"), unsafe_allow_html=True)
    with c2:
        eco = od["total"] - scenarios["Reserved 3 ans"]["total"]
        st.markdown(carte("Reserved 3 ans", fmt_usd(scenarios["Reserved 3 ans"]["total"]),
                          f"vs on-demand : -{fmt_usd(eco)} · bascule mois {be3 or '—'}"), unsafe_allow_html=True)
    with c3:
        st.markdown(carte("Cout de sortie (egress)", fmt_usd(od["cout_sortie"]),
                          "reversibilite / vendor lock-in"), unsafe_allow_html=True)
    st.caption(f"Sur {horizon} mois, l'on-demand cumule {fmt_usd(od['total'])}. L'engagement coute plus cher "
               "au depart (avance) puis devient rentable au point de bascule. Le cout de sortie materialise "
               "le risque de lock-in a integrer dans toute strategie multicloud.")


# ===========================================================================
# ONGLET — GOUVERNANCE
# ===========================================================================
with tab_gouv:
    st.markdown("<div class='cce-section'>Conformite &amp; gouvernance (guardrails)</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Evaluation automatique de la configuration contre les regles "
                "de la plateforme self-service. Configurez le contexte (tags, budget, regions...) dans la sidebar.</div>",
                unsafe_allow_html=True)

    coul = couleur_score(conformite["score"])
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        st.markdown(
            f"<div class='cce-card'><div class='label'>Score de conformite</div>"
            f"<div class='valeur' style='color:{coul}'>{conformite['score']:.0f} %</div>"
            f"<div class='sous'>Statut : <span class='cce-badge' style='background:{coul}'>{conformite['statut']}</span> "
            f"· {conformite['nb_ok']}/{conformite['nb_total']} regles respectees</div></div>",
            unsafe_allow_html=True)
    with c2:
        st.markdown(carte("Bloquantes", str(conformite["bloquantes"]), "a corriger imperativement"),
                    unsafe_allow_html=True)
    with c3:
        st.markdown(carte("Avertissements", str(conformite["avertissements"]), "a revoir"),
                    unsafe_allow_html=True)

    if conformite["violations"]:
        st.markdown("<div class='cce-section'>Violations &amp; remediations</div>", unsafe_allow_html=True)
        for v in conformite["violations"]:
            cs = couleur_severite(v["severite"])
            st.markdown(
                f"<div class='cce-reco' style='border-left:3px solid {cs}'>"
                f"<div class='titre'>{v['libelle']} "
                f"<span class='sev' style='background:{cs}22;color:{cs}'>{v['severite']}</span></div>"
                f"<div class='detail'>{v['detail']}</div>"
                f"<div class='gain' style='color:{COULEURS['ardoise']}'>Remediation : {v['remediation']}</div></div>",
                unsafe_allow_html=True)

    st.markdown("<div class='cce-section'>Regles respectees</div>", unsafe_allow_html=True)
    for p in conformite["passees"]:
        st.markdown(f"<div class='cce-pol'>✓ <b>{p['libelle']}</b> — {p['detail']}"
                    f"<span class='sev' style='background:{COULEURS['vert']}22;color:{COULEURS['vert']}'>{p['severite']}</span></div>",
                    unsafe_allow_html=True)


# ===========================================================================
# ONGLET — DIAGNOSTIC CONSEIL
# ===========================================================================
with tab_diag:
    st.markdown("<div class='cce-section'>Diagnostic priorise (restitution de mission)</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Recommandations classees par horizon, comme une trajectoire de "
                "transformation : gains rapides, optimisations structurelles, transformation de fond.</div>",
                unsafe_allow_html=True)
    diag = engine.diagnostic_conseil(infra, region, provider, conformite)
    colonnes = st.columns(3)
    horizons = [
        ("Quick wins", "Court terme", diag["quick_wins"], COULEURS["vert"]),
        ("Optimisations structurelles", "Moyen terme", diag["structurel"], COULEURS["ambre"]),
        ("Transformation", "Long terme", diag["transformation"], COULEURS["magenta"]),
    ]
    for col, (titre, horizon_lbl, items, coul) in zip(colonnes, horizons):
        with col:
            st.markdown(f"<div class='cce-section' style='margin-top:0.4rem'>{titre}</div>"
                        f"<div class='cce-section-desc'><span class='cce-badge' style='background:{coul}'>{horizon_lbl}</span></div>",
                        unsafe_allow_html=True)
            for it in items:
                st.markdown(
                    f"<div class='cce-reco' style='border-left:3px solid {coul}'>"
                    f"<div class='titre'>{it['titre']}</div>"
                    f"<div class='detail'>{it['detail']}</div>"
                    f"<div class='gain'>{it['gain']}</div></div>",
                    unsafe_allow_html=True)


# ===========================================================================
# ONGLET — SYNTHESE & EXPORT
# ===========================================================================
with tab_synth:
    st.markdown("<div class='cce-section'>Synthese &amp; livrable</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Recapitulatif de l'analyse et export d'un one-pager PDF "
                "« niveau cabinet » agregeant cout, carbone, conformite et TCO.</div>", unsafe_allow_html=True)

    comp = engine.comparer_providers(infra)
    horizon_pdf = 36
    scn_pdf = {k: engine.tco(infra, horizon_pdf, 0.02, k, provider) for k in data.ENGAGEMENTS}
    be1 = engine.break_even_mois(scn_pdf["On-demand"]["cumule"], scn_pdf["Reserved 1 an"]["cumule"])

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(carte("Cout mensuel", fmt_usd(cout["total"]), f"{provider} · {region}"), unsafe_allow_html=True)
    with c2:
        st.markdown(carte("Carbone total", fmt_kg(carbone["total"]) + " CO2/mois",
                          f"scope 2+3 · part S3 {carbone['part_scope3_pct']:.0f}%"), unsafe_allow_html=True)
    with c3:
        coul = couleur_score(conformite["score"])
        st.markdown(f"<div class='cce-card'><div class='label'>Conformite</div>"
                    f"<div class='valeur' style='color:{coul}'>{conformite['score']:.0f} %</div>"
                    f"<div class='sous'>{conformite['statut']}</div></div>", unsafe_allow_html=True)

    vms_lbl = ", ".join(f"{infra['vms'][t]} {t}" for t in data.TAILLES_VM if infra['vms'][t] > 0) or "aucune"
    payload = {
        "infra_lignes": [
            ["Machines virtuelles", vms_lbl],
            ["Stockage", f"{stockage_go} Go"],
            ["Region / Provider", f"{region} / {provider}"],
            ["Cout mensuel estime", fmt_usd(cout["total"])],
            ["Energie mensuelle", f"{engine.energie_mensuelle_kwh(infra['vms']):.0f} kWh"],
        ],
        "couts_providers": comp, "provider": provider, "region": region,
        "carbone": {"scope2": carbone["scope2"], "scope3": carbone["scope3"], "total": carbone["total"]},
        "recommandations": engine.recommandations(infra, region, provider),
        "conformite": conformite,
        "tco": {"On-demand": scn_pdf["On-demand"]["total"], "Reserved 1 an": scn_pdf["Reserved 1 an"]["total"],
                "Reserved 3 ans": scn_pdf["Reserved 3 ans"]["total"], "horizon_mois": horizon_pdf,
                "cout_sortie": scn_pdf["On-demand"]["cout_sortie"], "break_even_r1": be1},
    }
    pdf_bytes = pdf_report.build_one_pager(payload)
    st.download_button("Generer la synthese (PDF)", data=pdf_bytes,
                       file_name="synthese_cloud_cost_carbon.pdf", mime="application/pdf",
                       type="primary")
    st.caption("Le PDF est genere en memoire a chaque interaction ; il reflete la configuration courante.")

    st.markdown("<div class='cce-section'>Sources &amp; methodologie</div>", unsafe_allow_html=True)
    st.markdown("<div class='cce-section-desc'>Tracabilite des hypotheses : chaque chiffre du modele est "
                "rattache a une source publique nommee. Donnees consultees comme ordres de grandeur, "
                "non contractuelles.</div>", unsafe_allow_html=True)
    df_src = pd.DataFrame(data.SOURCES).rename(
        columns={"poste": "Poste", "hypothese": "Hypothese retenue", "source": "Source"})
    st.dataframe(df_src, width="stretch", hide_index=True)


# ===========================================================================
# PIED DE PAGE
# ===========================================================================
st.markdown(
    "<div class='cce-footer'>"
    "<strong>Avertissement.</strong> Estimateur pedagogique base sur des hypotheses et donnees publiques "
    "(ordres de grandeur). Ni outil de facturation reel ni audit certifie.<br>"
    "<strong>Sources &amp; hypotheses.</strong> Prix : grilles on-demand AWS EC2 / Azure VM / GCP Compute Engine. "
    "Carbone scope 2 : Electricity Maps &amp; Ember (Global Electricity Review). Scopes 2/3 : cadre GHG Protocol ; "
    f"scope 3 (fabrication) type Boavizta / ADEME Base Empreinte, amorti sur {data.DUREE_VIE_SERVEUR_ANS} ans. "
    f"PUE {data.PUE_DATACENTER} (Uptime Institute), {data.HEURES_PAR_MOIS} h/mois. Souverainete : US CLOUD Act / RGPD / "
    "SecNumCloud. Carbon-aware et latence modelises de facon simplifiee. "
    "<em>Detail complet : onglet « Synthese &amp; export » -> table Sources &amp; methodologie.</em>"
    "</div>",
    unsafe_allow_html=True,
)
