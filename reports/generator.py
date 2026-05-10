import io
import json
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable
)
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics import renderPDF
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

BLUE = colors.HexColor("#2563EB")
GRAY_900 = colors.HexColor("#0F172A")
GRAY_600 = colors.HexColor("#475569")
GRAY_400 = colors.HexColor("#94A3B8")
WHITE = colors.white
GREEN = colors.HexColor("#10B981")
AMBER = colors.HexColor("#F59E0B")
RED = colors.HexColor("#EF4444")

DIAG_COLORS = {
    "normal": (colors.HexColor("#f0fdf4"), colors.HexColor("#166534")),
    "lipemia": (colors.HexColor("#F1F5F9"), colors.HexColor("#334155")),
    "ictericia": (colors.HexColor("#fffbeb"), colors.HexColor("#92400e")),
    "hemolise": (colors.HexColor("#fff1f2"), colors.HexColor("#9f1239")),
}

DIAG_LABELS = {
    "normal": "Normal",
    "lipemia": "Lipemia",
    "ictericia": "Ictérica",
    "hemolise": "Hemólise",
}

SEVERITY_COLOR = {
    "Normal": GREEN,
    "Atenção": AMBER,
    "Alerta": RED,
}

SEVERITY_MAP = {
    "normal": "Normal",
    "lipemia": "Atenção",
    "ictericia": "Atenção",
    "hemolise": "Alerta",
}

DISCLAIMER = (
    "Este relatório é gerado automaticamente por análise visual de cor e destina-se exclusivamente "
    "a fins de triagem auxiliar. Não substitui o diagnóstico laboratorial clínico realizado por "
    "profissional habilitado. Os resultados devem ser interpretados em conjunto com dados clínicos "
    "e exames complementares."
)


def _hex_to_rgb(hex_color: str):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))


def generate_pdf(analise: dict, paciente: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
    )

    styles = getSampleStyleSheet()
    story = []

    # ── Header block ──────────────────────────────────────────────────────────
    header = Drawing(doc.width, 60)
    header.add(Rect(0, 0, doc.width, 60, fillColor=BLUE, strokeColor=None))
    header.add(String(16, 36, "LabVision", fontSize=22, fillColor=WHITE,
                      fontName="Helvetica-Bold"))
    header.add(String(16, 18, "Analisador Visual de Amostras Laboratoriais",
                      fontSize=10, fillColor=colors.HexColor("#BFDBFE"),
                      fontName="Helvetica"))
    ts = analise.get("criado_em", datetime.utcnow().isoformat())
    if isinstance(ts, datetime):
        ts_str = ts.strftime("%d/%m/%Y %H:%M")
    else:
        try:
            ts_str = datetime.fromisoformat(str(ts)).strftime("%d/%m/%Y %H:%M")
        except Exception:
            ts_str = str(ts)
    header.add(String(doc.width - 16, 18, ts_str, fontSize=9,
                      fillColor=colors.HexColor("#BFDBFE"),
                      fontName="Helvetica", textAnchor="end"))
    story.append(header)
    story.append(Spacer(1, 0.4*cm))

    # ── Section 1 – Patient data ───────────────────────────────────────────────
    story.append(Paragraph("Dados do Paciente",
                            ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold",
                                           textColor=GRAY_900, spaceAfter=6)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 0.25*cm))

    if paciente:
        nome = paciente.get("nome", "—")
        data_nasc = paciente.get("data_nasc") or "—"
        sexo_map = {"M": "Masculino", "F": "Feminino", "Outro": "Outro"}
        sexo = sexo_map.get(paciente.get("sexo", ""), paciente.get("sexo") or "—")
        obs = paciente.get("observacoes") or "—"
    else:
        nome = "Análise avulsa"
        data_nasc = "—"
        sexo = "—"
        obs = "—"

    pat_data = [
        ["Nome:", nome, "Sexo:", sexo],
        ["Nascimento:", str(data_nasc), "Observações:", obs],
    ]
    pat_table = Table(pat_data, colWidths=[3*cm, 7*cm, 3*cm, doc.width - 13*cm])
    pat_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (-1, -1), GRAY_900),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(pat_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Section 2 – Result ────────────────────────────────────────────────────
    story.append(Paragraph("Resultado da Análise",
                            ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold",
                                           textColor=GRAY_900, spaceAfter=6)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 0.25*cm))

    diag = analise.get("diagnostico", "normal")
    confianca = analise.get("confianca", 0.0)
    cor_hex = analise.get("cor_hex", "#CCCCCC")
    severidade = SEVERITY_MAP.get(diag, "Normal")
    bg_color, text_color = DIAG_COLORS.get(diag, (colors.HexColor("#F1F5F9"), GRAY_900))

    diag_label = DIAG_LABELS.get(diag, diag.capitalize())

    result_block = Drawing(doc.width, 70)
    result_block.add(Rect(0, 0, doc.width, 70, fillColor=bg_color,
                           strokeColor=colors.HexColor("#E2E8F0"), strokeWidth=1, rx=8, ry=8))
    # Colour circle
    try:
        r, g, b = _hex_to_rgb(cor_hex)
        circle_color = colors.Color(r, g, b)
    except Exception:
        circle_color = colors.HexColor("#CCCCCC")
    result_block.add(Rect(16, 15, 40, 40, fillColor=circle_color,
                           strokeColor=colors.white, strokeWidth=2, rx=20, ry=20))
    result_block.add(String(70, 46, diag_label, fontSize=16,
                             fontName="Helvetica-Bold", fillColor=text_color))
    result_block.add(String(70, 28, f"Cor detectada: {cor_hex}",
                             fontSize=10, fontName="Courier", fillColor=text_color))
    sev_color = SEVERITY_COLOR.get(severidade, GRAY_400)
    result_block.add(String(doc.width - 16, 46, severidade,
                             fontSize=12, fontName="Helvetica-Bold",
                             fillColor=sev_color, textAnchor="end"))
    result_block.add(String(doc.width - 16, 28,
                             f"Confiança: {confianca*100:.1f}%",
                             fontSize=10, fontName="Helvetica",
                             fillColor=text_color, textAnchor="end"))
    story.append(result_block)
    story.append(Spacer(1, 0.25*cm))

    # Confidence bar
    bar_w = doc.width * confianca
    conf_bar = Drawing(doc.width, 14)
    conf_bar.add(Rect(0, 4, doc.width, 6, fillColor=colors.HexColor("#E2E8F0"), strokeColor=None))
    conf_bar.add(Rect(0, 4, bar_w, 6, fillColor=BLUE, strokeColor=None))
    story.append(conf_bar)
    story.append(Spacer(1, 0.5*cm))

    # ── Section 3 – Category distribution ────────────────────────────────────
    story.append(Paragraph("Distribuição por Categoria",
                            ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold",
                                           textColor=GRAY_900, spaceAfter=6)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 0.25*cm))

    scores_raw = analise.get("scores", {})
    if isinstance(scores_raw, str):
        try:
            scores_raw = json.loads(scores_raw)
        except Exception:
            scores_raw = {}

    score_rows = [["Categoria", "Proporção", "Distribuição visual"]]
    for cond, label in DIAG_LABELS.items():
        pct = scores_raw.get(cond, 0.0)
        bar_str = "█" * int(pct * 40) + "░" * (40 - int(pct * 40))
        score_rows.append([label, f"{pct*100:.1f}%", bar_str[:20]])

    score_table = Table(score_rows, colWidths=[4*cm, 3*cm, doc.width - 7*cm])
    score_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("FONTNAME", (2, 1), (2, -1), "Courier"),
        ("FONTSIZE", (2, 1), (2, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("TEXTCOLOR", (0, 0), (-1, -1), GRAY_900),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(score_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Section 4 – Image quality ─────────────────────────────────────────────
    story.append(Paragraph("Qualidade da Imagem",
                            ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold",
                                           textColor=GRAY_900, spaceAfter=6)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 0.25*cm))

    qual_raw = analise.get("qualidade", {})
    if isinstance(qual_raw, str):
        try:
            qual_raw = json.loads(qual_raw)
        except Exception:
            qual_raw = {}

    overall_map = {"good": "Boa", "acceptable": "Aceitável", "poor": "Ruim"}
    qual_rows = [
        ["Iluminação", "Contraste", "Nitidez", "Avaliação Geral"],
        [
            f"{qual_raw.get('brightness', 0)*100:.0f}%",
            f"{qual_raw.get('contrast', 0)*100:.0f}%",
            f"{qual_raw.get('blur', 0)*100:.0f}%",
            overall_map.get(qual_raw.get("overall", ""), "—"),
        ],
    ]
    qual_table = Table(qual_rows, colWidths=[doc.width / 4] * 4)
    qual_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TEXTCOLOR", (0, 0), (-1, -1), GRAY_900),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(qual_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Section 5 – Clinical interpretation ──────────────────────────────────
    story.append(Paragraph("Interpretação Clínica",
                            ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold",
                                           textColor=GRAY_900, spaceAfter=6)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 0.25*cm))

    msg = analise.get("mensagem", "")
    story.append(Paragraph(msg, ParagraphStyle("body", fontSize=10, fontName="Helvetica",
                                                textColor=GRAY_600, leading=15,
                                                spaceAfter=12)))

    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 0.25*cm))
    story.append(Paragraph(DISCLAIMER,
                            ParagraphStyle("disc", fontSize=8, fontName="Helvetica-Oblique",
                                           textColor=GRAY_400, leading=12)))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph("Gerado por LabVision — resultado para triagem auxiliar",
                            ParagraphStyle("footer", fontSize=8, fontName="Helvetica",
                                           textColor=GRAY_400, alignment=TA_CENTER)))

    doc.build(story)
    return buf.getvalue()


def generate_txt(analise: dict, paciente: dict | None = None) -> str:
    ts = analise.get("criado_em", datetime.utcnow().isoformat())
    if isinstance(ts, datetime):
        ts_str = ts.strftime("%d/%m/%Y %H:%M")
    else:
        try:
            ts_str = datetime.fromisoformat(str(ts)).strftime("%d/%m/%Y %H:%M")
        except Exception:
            ts_str = str(ts)

    diag = analise.get("diagnostico", "")
    confianca = analise.get("confianca", 0.0)
    cor_hex = analise.get("cor_hex", "")
    severidade = SEVERITY_MAP.get(diag, "")

    scores_raw = analise.get("scores", {})
    if isinstance(scores_raw, str):
        try:
            scores_raw = json.loads(scores_raw)
        except Exception:
            scores_raw = {}

    qual_raw = analise.get("qualidade", {})
    if isinstance(qual_raw, str):
        try:
            qual_raw = json.loads(qual_raw)
        except Exception:
            qual_raw = {}

    overall_map = {"good": "Boa", "acceptable": "Aceitável", "poor": "Ruim"}

    lines = [
        "=" * 60,
        "  LabVision — Relatório de Análise de Amostra",
        "=" * 60,
        f"  Data/Hora: {ts_str}",
        "",
        "── DADOS DO PACIENTE " + "─" * 39,
    ]

    if paciente:
        lines += [
            f"  Nome:          {paciente.get('nome', '—')}",
            f"  Nascimento:    {paciente.get('data_nasc') or '—'}",
            f"  Sexo:          {paciente.get('sexo') or '—'}",
            f"  Observações:   {paciente.get('observacoes') or '—'}",
        ]
    else:
        lines.append("  Análise avulsa (sem paciente vinculado)")

    lines += [
        "",
        "── RESULTADO ─────────────────────────────────────────────",
        f"  Diagnóstico:   {DIAG_LABELS.get(diag, diag.capitalize())}",
        f"  Severidade:    {severidade}",
        f"  Confiança:     {confianca*100:.1f}%",
        f"  Cor detectada: {cor_hex}",
        "",
        "── DISTRIBUIÇÃO POR CATEGORIA ──────────────────────────────",
    ]

    for cond, label in DIAG_LABELS.items():
        pct = scores_raw.get(cond, 0.0)
        bar = "█" * int(pct * 20) + "░" * (20 - int(pct * 20))
        lines.append(f"  {label:<12} {bar} {pct*100:5.1f}%")

    lines += [
        "",
        "── QUALIDADE DA IMAGEM ──────────────────────────────────────",
        f"  Iluminação:    {qual_raw.get('brightness', 0)*100:.0f}%",
        f"  Contraste:     {qual_raw.get('contrast', 0)*100:.0f}%",
        f"  Nitidez:       {qual_raw.get('blur', 0)*100:.0f}%",
        f"  Avaliação:     {overall_map.get(qual_raw.get('overall', ''), '—')}",
        "",
        "── INTERPRETAÇÃO CLÍNICA ────────────────────────────────────",
    ]

    msg = analise.get("mensagem", "")
    for chunk in [msg[i:i+70] for i in range(0, len(msg), 70)]:
        lines.append(f"  {chunk}")

    lines += [
        "",
        "─" * 60,
        DISCLAIMER[:70],
        DISCLAIMER[70:] if len(DISCLAIMER) > 70 else "",
        "",
        "  Gerado por LabVision — resultado para triagem auxiliar",
        "=" * 60,
    ]

    return "\n".join(lines)
