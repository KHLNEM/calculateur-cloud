"""
pdf_report.py — Generateur de one-pager (livrable de conseil) en PDF
====================================================================

Produit une synthese PDF sobre, "niveau cabinet" (bleu nuit / gris), a partir
de donnees DEJA CALCULEES (ce module ne fait aucun calcul et ne depend pas de
Streamlit : il est pur et testable). Le PDF est genere EN MEMOIRE (BytesIO).

Entree : un dict `payload` assemble par l'app (cf. app.py, onglet Synthese).
Sortie : bytes du PDF, a passer a st.download_button.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, HRFlowable,
)

# Charte (alignee sur l'app)
ENCRE = colors.HexColor("#1B2A4A")
ARDOISE = colors.HexColor("#5A6B82")
MAGENTA = colors.HexColor("#E6007E")
LIGNE = colors.HexColor("#E6E9EF")
FOND_DOUX = colors.HexColor("#F7F8FA")


def _styles() -> dict:
    """Construit les styles de paragraphe (sobres, sans-serif Helvetica)."""
    base = getSampleStyleSheet()
    return {
        "titre": ParagraphStyle("titre", parent=base["Title"], fontName="Helvetica-Bold",
                                fontSize=20, textColor=ENCRE, alignment=TA_LEFT, spaceAfter=2),
        "soustitre": ParagraphStyle("soustitre", parent=base["Normal"], fontName="Helvetica",
                                    fontSize=10, textColor=ARDOISE, spaceAfter=2),
        "section": ParagraphStyle("section", parent=base["Heading2"], fontName="Helvetica-Bold",
                                  fontSize=12, textColor=ENCRE, spaceBefore=12, spaceAfter=6),
        "corps": ParagraphStyle("corps", parent=base["Normal"], fontName="Helvetica",
                                fontSize=9.5, textColor=ENCRE, leading=14),
        "petit": ParagraphStyle("petit", parent=base["Normal"], fontName="Helvetica",
                               fontSize=8, textColor=ARDOISE, leading=11),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName="Helvetica",
                              fontSize=9, textColor=ENCRE, leading=12),
        "cell_b": ParagraphStyle("cell_b", parent=base["Normal"], fontName="Helvetica-Bold",
                                fontSize=9, textColor=ENCRE, leading=12),
    }


def _table_style(header: bool = True) -> TableStyle:
    cmds = [
        ("GRID", (0, 0), (-1, -1), 0.5, LIGNE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        cmds += [
            ("BACKGROUND", (0, 0), (-1, 0), ENCRE),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, FOND_DOUX]),
        ]
    return TableStyle(cmds)


def build_one_pager(payload: dict) -> bytes:
    """Construit le PDF et renvoie ses bytes.

    `payload` attendu (toutes valeurs deja formatables) :
        {
          "infra_lignes": [[label, valeur], ...],
          "couts_providers": {"AWS": float, "Azure": float, "GCP": float},
          "provider": str, "region": str,
          "carbone": {"scope2": float, "scope3": float, "total": float},
          "recommandations": [{"type","titre","gain"}, ...],
          "conformite": {"score","statut","bloquantes","avertissements"},
          "tco": {"On-demand": float, "Reserved 1 an": float, "Reserved 3 ans": float,
                  "horizon_mois": int, "cout_sortie": float, "break_even_r1": int|None},
        }
    """
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=14 * mm,
        title="Cloud Cost & Carbon — Synthese",
    )
    s = _styles()
    el = []

    # --- En-tete ---
    el.append(Paragraph("Cloud Cost &amp; Carbon — Synthese", s["titre"]))
    el.append(Paragraph("Estimation FinOps + GreenIT — livrable indicatif", s["soustitre"]))
    el.append(Paragraph(f"Genere le {date.today().strftime('%d/%m/%Y')} · "
                        f"Provider : {payload['provider']} · Region : {payload['region']}", s["petit"]))
    el.append(Spacer(1, 4))
    el.append(HRFlowable(width="100%", thickness=2, color=MAGENTA, spaceAfter=8))

    # --- 1. Infrastructure analysee ---
    el.append(Paragraph("1. Infrastructure analysee", s["section"]))
    t_infra = Table([[Paragraph(l, s["cell"]), Paragraph(str(v), s["cell_b"])]
                     for l, v in payload["infra_lignes"]], colWidths=[70 * mm, 100 * mm])
    t_infra.setStyle(_table_style(header=False))
    el.append(t_infra)

    # --- 2. Comparatif de cout par provider ---
    el.append(Paragraph("2. Comparatif de cout mensuel par provider", s["section"]))
    rows = [["Provider", "Cout estime ($/mois)"]]
    moins_cher = min(payload["couts_providers"], key=payload["couts_providers"].get)
    for prov, c in payload["couts_providers"].items():
        marque = "  (le moins cher)" if prov == moins_cher else ""
        rows.append([prov + marque, f"{c:,.0f}".replace(",", " ")])
    t_cout = Table(rows, colWidths=[85 * mm, 85 * mm])
    t_cout.setStyle(_table_style())
    el.append(t_cout)

    # --- 3. Empreinte carbone (scope 2 + scope 3) ---
    el.append(Paragraph("3. Empreinte carbone (scope 2 + scope 3)", s["section"]))
    c = payload["carbone"]
    rows = [
        ["Poste", "kg CO2 / mois"],
        ["Scope 2 — electricite consommee", f"{c['scope2']:.1f}"],
        ["Scope 3 — fabrication (amortie)", f"{c['scope3']:.1f}"],
        ["Total", f"{c['total']:.1f}"],
    ]
    t_carb = Table(rows, colWidths=[120 * mm, 50 * mm])
    ts = _table_style()
    ts.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    t_carb.setStyle(ts)
    el.append(t_carb)

    # --- 4. Projection TCO ---
    el.append(Paragraph(f"4. Projection TCO sur {payload['tco']['horizon_mois']} mois", s["section"]))
    tco = payload["tco"]
    rows = [["Scenario", "Cout cumule ($)"]]
    for k in ("On-demand", "Reserved 1 an", "Reserved 3 ans"):
        rows.append([k, f"{tco[k]:,.0f}".replace(",", " ")])
    t_tco = Table(rows, colWidths=[85 * mm, 85 * mm])
    t_tco.setStyle(_table_style())
    el.append(t_tco)
    be = tco.get("break_even_r1")
    be_txt = f"Point de bascule Reserved 1 an vs On-demand : mois {be}." if be else \
        "Pas de point de bascule sur l'horizon."
    el.append(Spacer(1, 3))
    el.append(Paragraph(f"{be_txt} Cout de sortie estime (egress, reversibilite) : "
                        f"~{tco['cout_sortie']:,.0f} $.".replace(",", " "), s["petit"]))

    # --- 5. Conformite ---
    el.append(Paragraph("5. Conformite &amp; gouvernance", s["section"]))
    cf = payload["conformite"]
    el.append(Paragraph(
        f"Score de conformite : <b>{cf['score']:.0f}%</b> — statut : <b>{cf['statut']}</b> "
        f"({cf['bloquantes']} regle(s) bloquante(s), {cf['avertissements']} avertissement(s)).",
        s["corps"]))

    # --- 6. Recommandations cle ---
    el.append(Paragraph("6. Recommandations cles", s["section"]))
    for r in payload["recommandations"][:4]:
        el.append(Paragraph(f"<b>[{r['type']}] {r['titre']}</b> — {r['gain']}", s["corps"]))
        el.append(Spacer(1, 2))

    # --- Pied de page ---
    el.append(Spacer(1, 10))
    el.append(HRFlowable(width="100%", thickness=0.5, color=LIGNE, spaceAfter=6))
    el.append(Paragraph(
        "Document indicatif genere par le Cloud Cost &amp; Carbon Estimator (POC). "
        "Donnees publiques / hypotheses (PUE 1.2 — Uptime Institute, 730 h/mois, on-demand 24/7, "
        "amortissement materiel 4 ans). Ni facturation reelle ni audit certifie. "
        "Sources : grilles on-demand AWS EC2 / Azure VM / GCP Compute Engine ; carbone scope 2 "
        "Electricity Maps &amp; Ember ; scopes selon GHG Protocol ; scope 3 (fabrication) type "
        "Boavizta / ADEME Base Empreinte ; souverainete US CLOUD Act / RGPD / SecNumCloud.",
        s["petit"]))

    doc.build(el)
    return buf.getvalue()
