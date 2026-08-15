"""Generate the Chinese PDF analysis report from reproducible pipeline outputs.

All figures and tables are generated from ``results/`` files.  The semantic
chapter analysis uses a free, locally executed pretrained multilingual MiniLM
embedding model; it does not call a metered API.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd
from PIL import Image as PILImage
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
FIGURES = REPO / "figures"
DEFAULT_OUTPUT = REPO.parent / "分析报告.pdf"

PAGE_W, PAGE_H = A4
MARGIN_X = 18 * mm
MARGIN_TOP = 17 * mm
MARGIN_BOTTOM = 17 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X

# 黑白打印配色：仅使用黑、白和不同深浅的灰色。
NAVY = colors.HexColor("#111111")
BLUE = colors.HexColor("#2D2D2D")
CYAN = colors.HexColor("#707070")
ORANGE = colors.HexColor("#555555")
RED = colors.HexColor("#777777")
GREEN = colors.HexColor("#3F3F3F")
INK = colors.HexColor("#181818")
MUTED = colors.HexColor("#5E5E5E")
PALE = colors.HexColor("#EFEFEF")
LIGHT = colors.HexColor("#F7F7F7")
GRID = colors.HexColor("#B8B8B8")


def register_fonts() -> None:
    candidates = [
        ("CN", r"C:\Windows\Fonts\msyh.ttc"),
        ("CN-Bold", r"C:\Windows\Fonts\msyhbd.ttc"),
    ]
    for name, path in candidates:
        if Path(path).exists():
            pdfmetrics.registerFont(TTFont(name, path))
    if "CN" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("CN", r"C:\Windows\Fonts\simsun.ttc"))
    if "CN-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("CN-Bold", r"C:\Windows\Fonts\simhei.ttf"))


def load_data() -> tuple:
    summary = json.loads((RESULTS / "analysis_summary.json").read_text(encoding="utf-8"))
    company = pd.read_csv(RESULTS / "company_semantic_summary.csv", dtype={"股票代码": str})
    prompt = pd.read_csv(RESULTS / "prompt_metrics.csv")
    risk = pd.read_csv(RESULTS / "job_replacement_risk.csv")
    skills = pd.read_csv(RESULTS / "top_skills.csv")
    embedding = json.loads((RESULTS / "预训练嵌入_分析摘要.json").read_text(encoding="utf-8"))
    embedding_pairs = pd.read_csv(RESULTS / "预训练嵌入_相似公司.csv", dtype={"公司A代码": str, "公司B代码": str})
    embedding_coords = pd.read_csv(RESULTS / "预训练嵌入_公司坐标.csv", dtype={"股票代码": str})
    embedding_sections = pd.read_csv(RESULTS / "预训练嵌入_章节文本.csv", dtype={"股票代码": str})
    finance_ai = pd.read_csv(RESULTS / "公司财务与AI布局对比.csv", dtype={"股票代码": str})
    finance_groups = pd.read_csv(RESULTS / "公司财务与AI布局分组摘要.csv")
    finance_pairs = pd.read_csv(RESULTS / "公司财务差异与AI布局配对.csv")
    finance_summary = json.loads((RESULTS / "公司财务与AI布局分析摘要.json").read_text(encoding="utf-8"))
    company["股票代码"] = company["股票代码"].str.zfill(6)
    finance_ai["股票代码"] = finance_ai["股票代码"].str.zfill(6)
    return (summary, company, prompt, risk, skills, embedding, embedding_pairs,
            embedding_coords, embedding_sections, finance_ai, finance_groups,
            finance_pairs, finance_summary)


def black_white_figure(source: Path) -> Path:
    """生成供PDF使用的灰度图片，保留源图片不变。"""
    target = FIGURES / f"{source.stem}_black_white.png"
    with PILImage.open(source) as image:
        image.convert("L").save(target)
    return target


def styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "TitleCN", parent=base["Title"], fontName="CN-Bold", fontSize=25,
            leading=34, textColor=NAVY, alignment=TA_LEFT, spaceAfter=10,
        ),
        "subtitle": ParagraphStyle(
            "SubtitleCN", parent=base["Normal"], fontName="CN", fontSize=12,
            leading=19, textColor=MUTED,
        ),
        "h1": ParagraphStyle(
            "H1CN", parent=base["Heading1"], fontName="CN-Bold", fontSize=18,
            leading=24, textColor=NAVY, spaceAfter=7,
        ),
        "h2": ParagraphStyle(
            "H2CN", parent=base["Heading2"], fontName="CN-Bold", fontSize=12,
            leading=18, textColor=BLUE, spaceBefore=5, spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "BodyCN", parent=base["BodyText"], fontName="CN", fontSize=9.4,
            leading=15.3, textColor=INK, alignment=TA_JUSTIFY, spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "SmallCN", parent=base["BodyText"], fontName="CN", fontSize=7.3,
            leading=10.8, textColor=MUTED, spaceAfter=3,
        ),
        "callout": ParagraphStyle(
            "CalloutCN", parent=base["BodyText"], fontName="CN-Bold", fontSize=10.5,
            leading=16, textColor=NAVY, leftIndent=8, rightIndent=8, spaceAfter=3,
        ),
        "center": ParagraphStyle(
            "CenterCN", parent=base["BodyText"], fontName="CN", fontSize=9,
            leading=14, textColor=INK, alignment=TA_CENTER,
        ),
        "toc": ParagraphStyle(
            "TocCN", parent=base["BodyText"], fontName="CN", fontSize=10.5,
            leading=21, textColor=INK,
        ),
    }


def p(text: str, st: dict[str, ParagraphStyle], kind: str = "body") -> Paragraph:
    return Paragraph(text, st[kind])


def section_title(no: str, title: str, st: dict[str, ParagraphStyle], kicker: str = "") -> list:
    out = []
    if kicker:
        out.append(Paragraph(kicker, ParagraphStyle(
            "Kicker", fontName="CN-Bold", fontSize=8.2, leading=10,
            textColor=BLUE, spaceAfter=4,
        )))
    out.append(p(f"{no}　{title}", st, "h1"))
    out.append(RectRule())
    out.append(Spacer(1, 5 * mm))
    return out


class RectRule(Spacer):
    def __init__(self) -> None:
        super().__init__(1, 1.5 * mm)

    def draw(self) -> None:
        self.canv.setFillColor(BLUE)
        self.canv.rect(0, 0, 34 * mm, 1.5 * mm, stroke=0, fill=1)
        self.canv.setFillColor(GRID)
        self.canv.rect(36 * mm, 0.45 * mm, CONTENT_W - 36 * mm, 0.35 * mm, stroke=0, fill=1)


def card(title: str, value: str, note: str, st: dict[str, ParagraphStyle], width: float) -> Table:
    data = [[p(title, st, "small")], [Paragraph(value, ParagraphStyle(
        "Metric", fontName="CN-Bold", fontSize=20, leading=23, textColor=NAVY,
    ))], [p(note, st, "small")]]
    t = Table(data, colWidths=[width], rowHeights=[8 * mm, 11 * mm, 13 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.6, GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def metric_row(items: list[tuple[str, str, str]], st: dict[str, ParagraphStyle]) -> Table:
    gap = 3 * mm
    w = (CONTENT_W - gap * (len(items) - 1)) / len(items)
    cells = []
    for i, (title, value, note) in enumerate(items):
        cells.append(card(title, value, note, st, w))
        if i < len(items) - 1:
            cells.append(Spacer(gap, 1))
    widths = []
    for i in range(len(cells)):
        widths.append(w if i % 2 == 0 else gap)
    outer = Table([cells], colWidths=widths)
    outer.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return outer


def callout(text: str, st: dict[str, ParagraphStyle], color=PALE) -> Table:
    t = Table([[p(text, st, "callout")]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), color),
        ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def hbar_chart(labels: list[str], values: list[float], width=CONTENT_W, height=78 * mm,
               suffix="", max_value=None, palette=None) -> Drawing:
    d = Drawing(width, height)
    palette = palette or [BLUE] * len(labels)
    left = 42 * mm
    right = 20 * mm
    top = 7 * mm
    bottom = 5 * mm
    plot_w = width - left - right
    row_h = (height - top - bottom) / max(1, len(labels))
    vmax = max_value or (max(values) if values else 1)
    for i, (label, value) in enumerate(zip(labels, values)):
        y = height - top - (i + 0.72) * row_h
        bar_h = min(7 * mm, row_h * 0.52)
        d.add(String(left - 3 * mm, y + 1, label[:12], fontName="CN", fontSize=7.5,
                     fillColor=INK, textAnchor="end"))
        d.add(Rect(left, y - 0.5 * mm, plot_w, bar_h, fillColor=LIGHT, strokeColor=None))
        bw = max(1, plot_w * float(value) / vmax)
        d.add(Rect(left, y - 0.5 * mm, bw, bar_h, fillColor=palette[i % len(palette)], strokeColor=None))
        d.add(String(left + bw + 2 * mm, y + 1, f"{value:,.1f}{suffix}", fontName="CN",
                     fontSize=7.2, fillColor=MUTED))
    return d


def grouped_bar_chart(labels: list[str], series: list[tuple[str, list[float], colors.Color]],
                      width=CONTENT_W, height=80 * mm, percent=False) -> Drawing:
    d = Drawing(width, height)
    left, right, top, bottom = 17 * mm, 8 * mm, 14 * mm, 18 * mm
    pw, ph = width - left - right, height - top - bottom
    vmax = max(max(vals) for _, vals, _ in series) or 1
    if percent:
        vmax = 1.0
    for g in range(5):
        y = bottom + ph * g / 4
        d.add(Rect(left, y, pw, 0.2, fillColor=GRID, strokeColor=None))
        tick = vmax * g / 4
        label = f"{tick:.0%}" if percent else f"{tick:.0f}"
        d.add(String(left - 2 * mm, y - 2, label, fontName="CN", fontSize=6.7,
                     fillColor=MUTED, textAnchor="end"))
    group_w = pw / max(1, len(labels))
    bar_gap = 1.2 * mm
    bar_w = min(8 * mm, (group_w - 4 * mm) / max(1, len(series)))
    for i, label in enumerate(labels):
        x0 = left + i * group_w + (group_w - len(series) * bar_w - (len(series)-1)*bar_gap) / 2
        for j, (_, vals, color) in enumerate(series):
            value = float(vals[i])
            bh = ph * value / vmax
            d.add(Rect(x0 + j * (bar_w + bar_gap), bottom, bar_w, bh, fillColor=color, strokeColor=None))
        d.add(String(left + (i + 0.5) * group_w, bottom - 5 * mm, label[:8], fontName="CN",
                     fontSize=6.8, fillColor=INK, textAnchor="middle"))
    lx = left
    for name, _, color in series:
        d.add(Rect(lx, height - 7 * mm, 3 * mm, 3 * mm, fillColor=color, strokeColor=None))
        d.add(String(lx + 4 * mm, height - 6.4 * mm, name, fontName="CN", fontSize=7.2, fillColor=INK))
        lx += (len(name) * 3.2 + 16) * mm / 4
    return d


def scatter_plot(df: pd.DataFrame, width=CONTENT_W, height=89 * mm) -> Drawing:
    d = Drawing(width, height)
    left, right, top, bottom = 18 * mm, 13 * mm, 9 * mm, 17 * mm
    pw, ph = width - left - right, height - top - bottom
    x = df["AI核心词密度_每万字"].astype(float)
    y = df["AI招聘占比"].astype(float)
    xmax, ymax = max(x.max() * 1.08, 1), max(y.max() * 1.10, 0.05)
    xmed, ymed = x.median(), y.median()
    d.add(Rect(left, bottom, pw, ph, fillColor=LIGHT, strokeColor=GRID, strokeWidth=0.5))
    mx = left + pw * xmed / xmax
    my = bottom + ph * ymed / ymax
    d.add(Rect(mx, bottom, 0.35, ph, fillColor=GRID, strokeColor=None))
    d.add(Rect(left, my, pw, 0.35, fillColor=GRID, strokeColor=None))
    for _, r in df.iterrows():
        px = left + pw * float(r["AI核心词密度_每万字"]) / xmax
        py = bottom + ph * float(r["AI招聘占比"]) / ymax
        col = {"技术领先型": BLUE, "稳健应用型": GREEN, "技术聚焦型": ORANGE, "招聘扩张型": RED}.get(r["布局象限"], BLUE)
        d.add(Rect(px - 1.3 * mm, py - 1.3 * mm, 2.6 * mm, 2.6 * mm, fillColor=col, strokeColor=colors.white, strokeWidth=0.4))
        if float(r["AI核心词密度_每万字"]) >= x.quantile(.83) or float(r["AI招聘占比"]) >= y.quantile(.83):
            d.add(String(px + 2 * mm, py + 1, str(r["股票简称"])[:6], fontName="CN", fontSize=6.2, fillColor=INK))
    d.add(String(left + pw / 2, 2 * mm, "年报AI核心词密度（次/万字）", fontName="CN", fontSize=7.6, fillColor=MUTED, textAnchor="middle"))
    d.add(String(2 * mm, bottom + ph / 2, "AI招聘占比", fontName="CN", fontSize=7.6, fillColor=MUTED))
    d.add(String(left + 3 * mm, bottom + ph - 5 * mm, "招聘扩张型", fontName="CN-Bold", fontSize=7, fillColor=RED))
    d.add(String(mx + 3 * mm, bottom + ph - 5 * mm, "技术领先型", fontName="CN-Bold", fontSize=7, fillColor=BLUE))
    d.add(String(left + 3 * mm, bottom + 3 * mm, "稳健应用型", fontName="CN-Bold", fontSize=7, fillColor=GREEN))
    d.add(String(mx + 3 * mm, bottom + 3 * mm, "技术聚焦型", fontName="CN-Bold", fontSize=7, fillColor=ORANGE))
    return d


def financial_ai_scatter(df: pd.DataFrame, width=CONTENT_W, height=88 * mm) -> Drawing:
    """总资产-净利率散点图；点的深浅和大小表示AI核心词密度。"""
    d = Drawing(width, height)
    left, right, top, bottom = 20 * mm, 12 * mm, 8 * mm, 17 * mm
    pw, ph = width - left - right, height - top - bottom
    x = df["总资产_亿元"].astype(float).clip(lower=0.1).map(lambda v: math.log10(v))
    y = df["净利率"].astype(float)
    xmin, xmax = float(x.min()), float(x.max())
    ymin, ymax = min(float(y.min()), -0.05), max(float(y.max()), 0.15)
    xpad, ypad = (xmax - xmin) * 0.06, (ymax - ymin) * 0.08
    xmin, xmax, ymin, ymax = xmin - xpad, xmax + xpad, ymin - ypad, ymax + ypad
    d.add(Rect(left, bottom, pw, ph, fillColor=LIGHT, strokeColor=GRID, strokeWidth=0.5))

    for asset_tick in [10, 30, 100, 300, 1000, 3000]:
        tx = math.log10(asset_tick)
        if xmin <= tx <= xmax:
            px = left + pw * (tx - xmin) / (xmax - xmin)
            d.add(Rect(px, bottom, 0.25, ph, fillColor=GRID, strokeColor=None))
            d.add(String(px, bottom - 4.5 * mm, str(asset_tick), fontName="CN",
                         fontSize=6.4, fillColor=MUTED, textAnchor="middle"))
    for margin_tick in [-0.5, -0.25, 0, 0.25, 0.5, 0.75]:
        if ymin <= margin_tick <= ymax:
            py = bottom + ph * (margin_tick - ymin) / (ymax - ymin)
            d.add(Rect(left, py, pw, 0.25, fillColor=GRID, strokeColor=None))
            d.add(String(left - 2 * mm, py - 2, f"{margin_tick:.0%}", fontName="CN",
                         fontSize=6.4, fillColor=MUTED, textAnchor="end"))

    density = df["AI核心词密度_每万字"].astype(float)
    dmin, dmax = float(density.min()), float(density.max())
    label_idx = set(df.nlargest(5, "综合财务差异度").index) | set(df.nlargest(4, "AI核心词密度_每万字").index)
    for idx, row in df.iterrows():
        px = left + pw * (math.log10(max(float(row["总资产_亿元"]), 0.1)) - xmin) / (xmax - xmin)
        py = bottom + ph * (float(row["净利率"]) - ymin) / (ymax - ymin)
        intensity = (float(row["AI核心词密度_每万字"]) - dmin) / max(dmax - dmin, 1e-9)
        shade = int(175 - 145 * intensity)
        fill = colors.HexColor(f"#{shade:02x}{shade:02x}{shade:02x}")
        size = (1.8 + 1.7 * intensity) * mm
        d.add(Rect(px - size / 2, py - size / 2, size, size,
                   fillColor=fill, strokeColor=colors.white, strokeWidth=0.35))
        if idx in label_idx:
            d.add(String(px + 1.7 * mm, py + 1, str(row["股票简称"])[:6],
                         fontName="CN", fontSize=6.0, fillColor=INK))
    d.add(String(left + pw / 2, 2 * mm, "总资产（亿元，对数刻度）", fontName="CN",
                 fontSize=7.4, fillColor=MUTED, textAnchor="middle"))
    d.add(String(1.5 * mm, bottom + ph / 2, "归母净利率", fontName="CN",
                 fontSize=7.4, fillColor=MUTED))
    d.add(String(left + 3 * mm, height - 5 * mm, "方块越深/越大：AI核心词密度越高",
                 fontName="CN", fontSize=6.5, fillColor=MUTED))
    return d


def embedding_scatter(df: pd.DataFrame, section: str, width=CONTENT_W, height=86 * mm) -> Drawing:
    """Draw the two-dimensional SVD projection of one pretrained-embedding section."""
    part = df[df["章节"] == section].copy()
    d = Drawing(width, height)
    left, right, top, bottom = 17 * mm, 12 * mm, 9 * mm, 15 * mm
    pw, ph = width - left - right, height - top - bottom
    x = part["坐标1"].astype(float)
    y = part["坐标2"].astype(float)
    xmin, xmax = float(x.min()), float(x.max())
    ymin, ymax = float(y.min()), float(y.max())
    xpad = max((xmax - xmin) * 0.10, 1e-6)
    ypad = max((ymax - ymin) * 0.12, 1e-6)
    xmin, xmax = xmin - xpad, xmax + xpad
    ymin, ymax = ymin - ypad, ymax + ypad
    d.add(Rect(left, bottom, pw, ph, fillColor=LIGHT, strokeColor=GRID, strokeWidth=0.5))
    if xmin <= 0 <= xmax:
        zx = left + pw * (0 - xmin) / (xmax - xmin)
        d.add(Rect(zx, bottom, 0.3, ph, fillColor=GRID, strokeColor=None))
    if ymin <= 0 <= ymax:
        zy = bottom + ph * (0 - ymin) / (ymax - ymin)
        d.add(Rect(left, zy, pw, 0.3, fillColor=GRID, strokeColor=None))
    label_idx = set(part.nlargest(4, "坐标1").index) | set(part.nsmallest(4, "坐标1").index)
    for idx, r in part.iterrows():
        px = left + pw * (float(r["坐标1"]) - xmin) / (xmax - xmin)
        py = bottom + ph * (float(r["坐标2"]) - ymin) / (ymax - ymin)
        d.add(Rect(px - 1.2 * mm, py - 1.2 * mm, 2.4 * mm, 2.4 * mm,
                   fillColor=BLUE, strokeColor=colors.white, strokeWidth=0.35))
        if idx in label_idx:
            d.add(String(px + 1.8 * mm, py + 0.7, str(r["股票简称"])[:6],
                         fontName="CN", fontSize=6.1, fillColor=INK))
    d.add(String(left + pw / 2, 2 * mm, "预训练嵌入SVD坐标1", fontName="CN",
                 fontSize=7.3, fillColor=MUTED, textAnchor="middle"))
    d.add(String(1.5 * mm, bottom + ph / 2, "坐标2", fontName="CN", fontSize=7.3, fillColor=MUTED))
    return d


def make_table(data: list[list], widths: list[float], header=True, font_size=7.2,
               alignments: dict[int, str] | None = None) -> Table:
    wrapped = []
    for r, row in enumerate(data):
        wrapped.append([
            Paragraph(str(v), ParagraphStyle(
                f"T{r}{c}", fontName="CN-Bold" if (header and r == 0) else "CN",
                fontSize=font_size, leading=font_size + 3, textColor=colors.white if (header and r == 0) else INK,
                alignment=TA_LEFT,
            )) for c, v in enumerate(row)
        ])
    t = Table(wrapped, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY if header else colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for r in range(1 if header else 0, len(data)):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), LIGHT))
    if alignments:
        for col, align in alignments.items():
            style.append(("ALIGN", (col, 1 if header else 0), (col, -1), align))
    t.setStyle(TableStyle(style))
    return t


def page_decor(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, PAGE_H - 7 * mm, PAGE_W, 7 * mm, stroke=0, fill=1)
    if doc.page > 1:
        canvas.setFont("CN", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN_X, 8 * mm, "AI金融科技上市公司的业务布局与人才需求分析")
        canvas.drawRightString(PAGE_W - MARGIN_X, 8 * mm, f"{doc.page}")
    canvas.restoreState()


class ReportDoc(BaseDocTemplate):
    def __init__(self, filename: str):
        super().__init__(
            filename, pagesize=A4, leftMargin=MARGIN_X, rightMargin=MARGIN_X,
            topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM,
            title="AI金融科技上市公司的业务布局与人才需求分析",
            author="待填写学号+待填写姓名",
            subject="数字金融模拟实训课程作业",
        )
        frame = Frame(MARGIN_X, MARGIN_BOTTOM, CONTENT_W, PAGE_H - MARGIN_TOP - MARGIN_BOTTOM, id="main")
        self.addPageTemplates(PageTemplate(id="report", frames=[frame], onPage=page_decor))


def build_report(output: Path) -> None:
    register_fonts()
    st = styles()
    (summary, company, prompt, risk, skills, embedding, embedding_pairs,
     embedding_coords, embedding_sections, finance_ai, finance_groups,
     finance_pairs, finance_summary) = load_data()
    rec = summary["recruitment"]
    dq = summary["data_quality"]
    mda = summary["mda"]
    story: list = []

    # 1 cover
    story += [Spacer(1, 28 * mm), p("数字金融模拟实训 · 暑期实践课程作业", st, "subtitle"), Spacer(1, 8 * mm),
              p("AI金融科技上市公司的<br/>业务布局与人才需求分析", st, "title"), Spacer(1, 7 * mm)]
    story.append(callout("基于30家A股样本、60份管理层讨论与分析文本、预训练嵌入模型与17,610条招聘记录的可复现分析", st))
    story += [Spacer(1, 30 * mm), make_table([
        ["作业题目", "AI金融科技上市公司的业务布局与人才需求分析"],
        ["课程", "数字金融模拟实训"],
        ["小组成员", "待填写（3—4人）"],
        ["学号+姓名", "待填写学号+待填写姓名"],
        ["完成日期", "2026年7月31日"],
    ], [35 * mm, CONTENT_W - 35 * mm], header=False, font_size=9),
              Spacer(1, 25 * mm), PageBreak()]

    # 2 executive summary
    story += section_title("摘　要", "研究设计与核心结论", st, "EXECUTIVE SUMMARY")
    story.append(p("本报告围绕“公司业务布局—财务差异—人才需求—人机协同”建立一条端到端分析链：先规范化股票代码、日期、薪资与缺失值，再从2025年年度管理层讨论与分析（MD&amp;A）中逐家公司提取“业务概要、核心竞争力、研发投入”三类章节；使用预训练多语言MiniLM模型生成384维句向量，并以余弦相似度、SVD投影和聚类分析章节语义；同时从年报正文或资产项目占比提取总资产、营业收入与归母净利润，比较财务差异与六类AI技术布局。随后对2025年招聘数据进行岗位、技能、学历、经验和AI技术栈抽取，并通过Prompt契约实验与五维岗位替代风险量表形成职业与组织建议。", st))
    story.append(metric_row([
        ("样本公司", "30家", "2025年年度与半年度MD&A齐全"),
        ("招聘记录", "17,610条", "2024—2026原始汇总；2025为主分析年"),
        ("预训练嵌入", "90组", "30家公司×3类章节，384维向量"),
    ], st))
    story += [Spacer(1, 5 * mm), p("核心发现", st, "h2")]
    for txt in [
        "2025年去重后有效招聘记录为7,402条，其中核心AI相关岗位1,006条，占13.59%；薪资区间中位数为10,000—15,000元/月。",
        "三类章节标题在30家公司中全部命中。核心竞争力章节的公司间平均语义相似度最高（0.844），研发投入最低（0.719），表明研发披露的公司差异更大。",
        "业务概要最相似公司对为财富趋势—凌志软件（0.901），核心竞争力为恒生电子—大智慧（0.933），研发投入为税友股份—顶点软件（0.920）。相似度表示披露语义接近，不等于经营绩效相同。",
        "招聘量与年报AI表达呈现四象限：9家技术领先型、9家稳健应用型、6家技术聚焦型、6家招聘扩张型，可用于比较投入表达与人才动作的一致性。",
        "资产规模与AI核心词密度的Spearman相关系数仅为-0.045，净利率与AI核心词密度为-0.057；财务差异较小与较大公司对的AI布局相似度中位数分别为0.876和0.852，表明规模或盈利差距不能单独解释AI技术路线。",
        "规则量表显示测试/质量岗位替代风险最高（65.2分），产品/项目最低（26.4分）；风险反映任务可自动化程度，不表示岗位会整体消失。",
        "Prompt从自然语言指令迭代到Schema约束、再到少样本与校验规则后，离线抽取逻辑的JSON有效率从0提升至100%，核心字段准确率从12.5%提升至100%。",
    ]:
        story.append(p(f"• {txt}", st))
    story.append(callout("最重要的边界：4家公司总资产来自正文直接披露，26家公司由资产项目金额/占比反推，受占比四舍五入影响；财务与AI布局关系仅作30家公司样本内描述，不作因果推断。", st, LIGHT))
    story.append(PageBreak())

    # 3 TOC and rubric mapping
    story += section_title("目录", "章节与评分点映射", st, "DELIVERABLE MAP")
    toc_rows = [
        ["作业模块", "报告章节", "证据产物", "对应分值"],
        ["公司筛选与数据收集", "第1—3章", "质量审计、清洗流程、样本覆盖", "20"],
        ["产品范围语义分析", "第4—13章", "预训练向量、财务差异、词库与图谱", "30"],
        ["Prompt职位结构化分析", "第14—19章", "3套模板、36条分层样本、稳定性指标", "30"],
        ["人类与机器协同", "第20—23章", "替代风险量表、协同流程、职业建议", "20"],
        ["加分项", "全篇可视化", "矢量图表、关系图谱、10分钟PPT", "最高+6"],
    ]
    story.append(make_table(toc_rows, [43*mm, 38*mm, 74*mm, 20*mm], font_size=7.8))
    story += [Spacer(1, 7*mm), p("交付件互相引用关系", st, "h2"),
              p("PDF负责论证；代码仓库负责复现；Prompt设计文档保留完整模板、Schema与实验记录；PPT负责10分钟口头汇报。仓库中的 <font name='Courier'>src/analysis_pipeline.py</font> 生成CSV/JSON结果，<font name='Courier'>src/report_builder.py</font> 和 <font name='Courier'>src/build_presentation.mjs</font> 分别消费这些结果。", st),
              p("报告页码为生成后的物理页码；目录采用模块映射而非传统自动页码目录，以避免脚本迭代时目录错位。", st, "small"),
              PageBreak()]

    # 4 data source
    story += section_title("01", "研究对象与数据来源", st, "DATA FOUNDATION")
    story.append(metric_row([
        ("MD&A文本", "60份", "30家×年度/半年度各1份"),
        ("招聘原始记录", "17,610条", "2024: 8,436；2025: 8,788；2026: 386"),
        ("分析主期", "2025年", "年报与完整年度招聘可对齐"),
    ], st))
    story += [Spacer(1, 5*mm), p("样本选择", st, "h2"),
              p("样本由用户提供的30家AI金融科技相关A股上市公司构成，覆盖银行IT、金融软件、数据服务、智能风控、数字营销与企业数字化等方向。2025年年报管理层讨论与分析是必选文本；2025年招聘信息作为完整年度横截面。2024年用于覆盖与质量对照，2026年仅用于观察早期信号。", st),
              p("原始文件", st, "h2")]
    src_rows = [
        ["文件", "内容", "本报告用途"],
        ["30家公司管理层讨论与分析.zip", "30家公司2025-06-30/12-31文本", "语义、产品方向与财务差异分析"],
        ["30家企业招聘数据2024.xlsx", "2024年招聘抓取", "跨期质量与覆盖参照"],
        ["2025年上市公司招聘信息.xlsx", "2025年招聘抓取", "职位结构化主分析"],
        ["26年20家企业招聘信息汇总.xlsx", "2026年1月3日—3月9日", "阶段性信号，不作全年比较"],
    ]
    story.append(make_table(src_rows, [61*mm, 58*mm, 56*mm], font_size=7.2))
    story += [Spacer(1, 5*mm), callout("公司官网产品页未包含在提供资料中，也未在离线条件下补造。知识图谱因此依据MD&A文本中的产品、技术与场景线索构建。", st), PageBreak()]

    # 5 data quality
    story += section_title("02", "数据质量审计", st, "QUALITY BEFORE MODELING")
    qrows = [["年度", "原始行", "业务去重后", "重复率", "股票代码覆盖", "≥50条公司", "日期覆盖"]]
    for yr in ["2024", "2025", "2026"]:
        q = dq[yr]
        qrows.append([yr, f"{q['raw_rows']:,}", f"{q['dedup_rows']:,}", f"{q['business_duplicate_rate']:.1%}",
                      q["stock_code_count"], q["codes_at_least_50"], f"{q['release_date_min']}—{q['release_date_max']}"])
    story.append(make_table(qrows, [18*mm, 23*mm, 25*mm, 21*mm, 23*mm, 23*mm, 43*mm], font_size=7.3))
    story += [Spacer(1, 6*mm), p("关键质量问题", st, "h2")]
    issues = [
        "股票代码在Excel中被识别为数值，必须补齐为6位字符串，否则000555等公司无法与年报匹配。",
        "2025年共有2,509条发布日期以Excel序列号存储，需要转换为标准日期；不同招聘平台的字段语义和类别枚举不一致。",
        "按“代码+职位+地点+描述+发布日期”去重后，2025年减少1,386条（15.77%），避免同一职位重复抓取放大需求。",
        "作业提出每家公司至少50条招聘信息，但2025年仅24/30家公司满足；对低覆盖公司只报告事实，不做排名外推。",
        "招聘人数和截止日期字段缺失率高，因此本报告以“岗位记录数”而非“计划招聘人数”作为规模指标。",
    ]
    for item in issues:
        story.append(p(f"• {item}", st))
    story.append(callout("数据质量规则先于模型：若输入口径不统一，再复杂的模型也只会稳定地产生偏差。", st))
    story.append(PageBreak())

    # 6 cleaning process
    story += section_title("03", "清洗、特征与可复现流程", st, "MACHINE-LEARNING WORKFLOW")
    flow = [["步骤", "处理动作", "产出/检查"]]
    for row in [
        ["1. 读取", "逐表读取Excel；解压并索引60份文本", "记录文件、Sheet、行数、编码"],
        ["2. 规范化", "股票代码补零；统一空值、日期、城市、学历和薪资", "字段类型稳定"],
        ["3. 去重", "以业务键去重，保留可追溯原始字段", "重复率审计"],
        ["4. 章节提取", "定位业务概要、核心竞争力、研发投入标题；保留提取证据", "30家公司×3类章节"],
        ["5. 预训练嵌入", "MiniLM生成384维向量；4个代表分块取均值", "90组章节向量与余弦相似度"],
        ["6. 结构化", "规则+Prompt契约提取岗位、薪资、技能等", "JSONL与评估指标"],
        ["7. 验证", "断言公司数、行数、日期、薪资、JSON有效性", "失败即中断"],
        ["8. 输出", "CSV/JSON/SVG/PNG/PDF/PPTX", "端到端可复跑"],
    ]:
        flow.append(row)
    story.append(make_table(flow, [24*mm, 88*mm, 63*mm], font_size=7.5))
    story += [Spacer(1, 6*mm), p("偏差控制", st, "h2"),
              p("来源平台在年度间发生显著切换，因此不将2024—2026总量变化解释为企业真实招聘增减；2026仅覆盖约两个月，不能直接年化。文本词频采用每万字密度而非绝对次数，降低文档长度偏差。公司四象限使用样本中位数切分，只表达相对位置。", st),
              callout("模型复现：先运行中文脚本准备章节文本，再由Transformers.js在浏览器本机生成向量，最后汇总CSV/JSON并构建报告。整个过程不调用计费API。", st), PageBreak()]

    # 7 semantic methodology
    story += section_title("04", "预训练嵌入与章节语义分析方法", st, "FREE LOCAL PRETRAINED EMBEDDINGS")
    story.append(p("本报告实际使用预训练句向量模型 <font name='Courier'>sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2</font>。模型将中文句段映射为384维稠密向量，适合相似度、聚类和语义检索。为避免API费用，采用其Transformers.js兼容的量化ONNX版本，在本机浏览器中完成推理；既没有把TF-IDF冒充预训练模型，也没有产生在线模型调用费用。", st))
    method_rows = [["环节", "实际处理", "可核查产出"],
                   ["章节定位", "逐家公司匹配业务概要、核心竞争力、研发投入标题", "90/90章节均为标题命中"],
                   ["代表分块", "每个章节窗口等距取4段，每段108字并带章节标签", "共360个模型输入"],
                   ["预训练嵌入", "多语言MiniLM，q8量化ONNX，均值池化并L2归一化", "360×384原始分块向量"],
                   ["章节合成", "同一公司同一章节的4个向量取均值后再次归一化", "30×3=90个章节向量"],
                   ["比较分析", "余弦相似度；SVD二维投影；三章节拼接后四组聚类", "相似公司表、坐标表、分组表"]]
    story.append(make_table(method_rows, [29*mm, 91*mm, 55*mm], font_size=7.35))
    coverage_rows = [["章节", "标题命中", "关键词窗口", "位置回退"]]
    for section in ["业务概要", "核心竞争力", "研发投入"]:
        cov = embedding["coverage"].get(section, {})
        coverage_rows.append([section, cov.get("标题命中", 0), cov.get("关键词窗口", 0), cov.get("文档位置回退", 0)])
    story += [Spacer(1, 5*mm), p("章节覆盖与运行记录", st, "h2"),
              make_table(coverage_rows, [45*mm, 43*mm, 43*mm, 43*mm], font_size=7.8),
              Spacer(1, 4*mm),
              callout(f"实际运行：{embedding['companies']}家公司、{embedding['sections']}个章节、{embedding['chunks']}个分块、{embedding['vector_dimension']}维；Transformers.js本地推理耗时{embedding['raw_runtime'].get('elapsed_seconds', 0):.2f}秒。模型许可证为Apache-2.0。", st),
              p("边界：PDF抽取文本被压缩成连续字符串，标题之后采用固定窗口，再从窗口等距抽取短段。该方法能稳定对齐三类主题，但不等同于完整章节边界识别；相似度只反映披露语义，不代表收入、利润或研发成果相同。", st, "small"), PageBreak()]

    # 8-10 section-specific pretrained semantic results
    section_pages = [
        ("05", "业务概要语义分布", "业务概要", "BUSINESS OVERVIEW EMBEDDINGS",
         "业务概要平均相似度为0.778，表明样本公司共享金融IT、软件服务与数字化解决方案等行业语言，但仍保留较明显的业务边界。财富趋势与凌志软件的披露语义最接近；这一结果应回到原文核验其客户、产品与交付模式，而不能直接解释为公司基本面相同。"),
        ("06", "核心竞争力语义分布", "核心竞争力", "CORE COMPETENCE EMBEDDINGS",
         "核心竞争力平均相似度为0.844，是三类章节中最高。多数企业集中强调研发能力、行业经验、客户资源、人才与交付体系，披露模板化程度较高。恒生电子与大智慧的该章节相似度最高，但竞争地位仍需结合财务、市场份额和产品证据判断。"),
        ("07", "研发投入语义分布", "研发投入", "R&D INVESTMENT EMBEDDINGS",
         "研发投入平均相似度为0.719，是三类章节中最低，且标准差最大（0.118）。这表明企业在研发人员、费用投入、专利软著、技术平台和产品化路径上的披露差异更明显。税友股份与顶点软件的研发语义最接近，反映披露内容组合相似，而不是投入金额相等。"),
    ]
    for page_no, page_title, section, kicker, interpretation in section_pages:
        metric = embedding["section_metrics"][section]
        top_pair = "—".join(metric["最相似公司对"])
        story += section_title(page_no, page_title, st, kicker)
        story.append(metric_row([
            ("平均公司间相似度", f"{metric['平均公司间相似度']:.3f}", "30家公司两两余弦相似度均值"),
            ("相似度范围", f"{metric['最低相似度']:.3f}—{metric['最高相似度']:.3f}", "披露语义的样本内跨度"),
            ("最相似公司对", top_pair, f"余弦相似度 {metric['最相似公司对相似度']:.3f}"),
        ], st))
        story += [Spacer(1, 4*mm), embedding_scatter(embedding_coords, section),
                  p(f"图　{section}预训练嵌入的SVD二维投影。点越接近表示语义向量越接近；二维仅用于展示。", st, "small")]
        top_pairs = embedding_pairs[embedding_pairs["章节"] == section].sort_values("排名").head(5)
        pair_rows = [["排名", "公司A", "公司B", "余弦相似度"]]
        for _, row in top_pairs.iterrows():
            pair_rows.append([int(row["排名"]), row["公司A"], row["公司B"], f"{float(row['余弦相似度']):.3f}"])
        story += [make_table(pair_rows, [22*mm, 51*mm, 51*mm, 51*mm], font_size=7.6),
                  Spacer(1, 4*mm), p(interpretation, st), PageBreak()]

    # 8 lexicon
    story += section_title("08", "AI金融技术关键词词库", st, "203 TERMS / 6 DIRECTIONS")
    lex_rows = [
        ["技术方向", "代表关键词", "解释"],
        ["基础模型与算法", "AI、人工智能、机器学习、深度学习、Transformer、NLP、OCR", "模型与感知基础"],
        ["大模型与智能交互", "大模型、LLM、RAG、智能体、Copilot、提示工程、多模态", "生成式AI与交互"],
        ["数据与知识工程", "大数据、数据湖、知识图谱、向量数据库、数据治理、主数据", "数据资产与检索"],
        ["金融场景与产品", "智能风控、反欺诈、信贷、量化、智能投顾、财务SaaS", "业务落地场景"],
        ["工程平台与信创", "云原生、微服务、分布式、容器、DevOps、信创、国产化", "交付与基础设施"],
        ["安全治理与可信AI", "隐私计算、联邦学习、可解释AI、模型风险、等保、审计", "合规与可信"],
    ]
    story.append(make_table(lex_rows, [39*mm, 79*mm, 57*mm], font_size=7.4))
    story += [Spacer(1, 5*mm), p("双口径设计", st, "h2"),
              p("“技术词库”用于刻画公司整体数字技术版图；“核心AI词表”用于识别真正与模型、算法、生成式AI或智能化任务有关的招聘与文本。若把数据库、Java、云计算等全部视为AI，会把普通软件岗位误判为AI岗位。初版实验出现这一问题后，最终流程将两套口径拆分。", st),
              p("年度MD&A共识别技术词库命中9,011次，其中核心AI词4,529次；半年度分别为4,782次与2,281次。密度指标按文本字符数换算为每万字次数。", st),
              callout("词库不是“真值”：同一个词可能出现在风险披露、行业趋势或竞争者描述中。报告用它做筛选与比较，并保留人工核验入口。", st, LIGHT), PageBreak()]

    # 9 AI intensity chart
    story += section_title("09", "公司年报AI表达强度", st, "ANNUAL MDA CORE-AI DENSITY")
    top = company.sort_values("AI核心词密度_每万字", ascending=False).head(12)
    story.append(hbar_chart(top["股票简称"].tolist(), top["AI核心词密度_每万字"].astype(float).tolist(), suffix=""))
    story += [Spacer(1, 3*mm), p("图1　2025年年度MD&A核心AI词密度前12家公司（次/万字）", st, "small"),
              p("合合信息、信雅达、科蓝软件、凌志软件、中科金财等公司的AI核心词密度较高，表明其MD&A中对算法、大模型、智能化等主题的表达更集中。科蓝软件的广义技术词密度尤其高，主方向为工程平台与信创，提示“AI叙事”与基础软件交付能力同时存在。", st),
              callout("解释纪律：词频反映披露语言与技术关注，不直接等同于研发强度、产品收入、资产规模或盈利能力。", st), PageBreak()]

    # 10 semantic quadrants
    story += section_title("10", "技术表达与招聘动作四象限", st, "COMPANY COMPARISON WITH PROXIES")
    story.append(scatter_plot(company))
    story += [Spacer(1, 2*mm), p("图2　年报AI核心词密度 × 2025年AI招聘占比。中位数切分，仅用于样本内相对比较。", st, "small")]
    q = summary["company_quadrants"]
    qrows = [["象限", "公司数", "含义", "解读建议"],
             ["技术领先型", q.get("技术领先型", 0), "年报密度高、AI招聘占比高", "战略表达与人才动作较一致"],
             ["技术聚焦型", q.get("技术聚焦型", 0), "年报密度高、AI招聘占比低", "可能依赖既有团队或外部交付"],
             ["招聘扩张型", q.get("招聘扩张型", 0), "年报密度低、AI招聘占比高", "人才动作可能领先于披露语言"],
             ["稳健应用型", q.get("稳健应用型", 0), "两项均低", "技术布局更分散或披露较克制"]]
    story.append(make_table(qrows, [32*mm, 20*mm, 63*mm, 60*mm], font_size=7.3))
    story += [Spacer(1, 4*mm), callout("四象限回答“表达与招聘是否一致”；下一章进一步加入资产规模和归母净利率，检验财务差异能否解释AI技术路线。", st), PageBreak()]

    # 11 financial scale, profitability and AI layout
    corr = finance_summary["相关系数"]
    story += section_title("11", "资产、盈利差异与AI技术布局", st, "FINANCIAL DIFFERENCE × AI LAYOUT")
    story.append(metric_row([
        ("总资产跨度", f"{finance_summary['总资产最小值_亿元']:.1f}—{finance_summary['总资产最大值_亿元']:.0f}亿", "样本内最大/最小相差约453倍"),
        ("盈利状态", f"{finance_summary['正盈利公司数']}盈 / {finance_summary['亏损公司数']}亏", "归母净利润口径；1家公司用扣非代理"),
        ("规模×AI密度", f"ρ={corr['资产规模与AI核心词密度_Spearman']:.3f}", "Spearman相关接近0"),
    ], st))
    story += [Spacer(1, 5*mm), financial_ai_scatter(finance_ai),
              p("图3　总资产、归母净利率与年报AI核心词密度。横轴采用对数刻度，方块越深/越大表示AI核心词密度越高。", st, "small"),
              p(f"结果显示，资产规模与AI核心词密度的秩相关系数为{corr['资产规模与AI核心词密度_Spearman']:.3f}，与AI布局广度为{corr['资产规模与AI布局广度_Spearman']:.3f}；净利率与AI核心词密度为{corr['净利率与AI核心词密度_Spearman']:.3f}。三项均接近零，样本中没有出现“资产越大或利润率越高，AI披露就越强”的单调关系。", st),
              callout("财务口径：总资产4家由正文直接披露，26家由资产项目金额/占比的多项中位数反推；收入与利润优先使用正文，缺失时使用年报表格。反推值适合分组，不替代审计报表。", st, LIGHT), PageBreak()]

    # 12 grouped comparison and pairwise evidence
    story += section_title("12", "不同财务画像公司的AI布局异同", st, "GROUPS & PAIRWISE EVIDENCE")
    grows = [["维度", "组别", "公司数", "资产中位数", "净利率", "AI密度", "AI招聘", "布局广度", "共同主方向"]]
    for _, row in finance_groups.iterrows():
        grows.append([
            row["分组维度"], row["组别"], int(row["公司数"]),
            f"{row['总资产中位数_亿元']:.1f}亿", f"{row['净利率中位数']:.1%}",
            f"{row['AI核心词密度中位数_每万字']:.1f}", f"{row['AI招聘占比中位数']:.1%}",
            f"{row['AI布局广度均值']:.3f}", row["主要技术方向众数"],
        ])
    story.append(make_table(grows, [19*mm, 16*mm, 13*mm, 22*mm, 17*mm, 17*mm, 17*mm, 18*mm, 40*mm], font_size=6.3))
    low_sim = finance_summary["财务差异较小公司对_AI相似度中位数"]
    high_sim = finance_summary["财务差异较大公司对_AI相似度中位数"]
    story += [Spacer(1, 5*mm), metric_row([
        ("财务相近公司对", f"AI相似度 {low_sim:.3f}", "财务差异度最低25%"),
        ("财务差异公司对", f"AI相似度 {high_sim:.3f}", "财务差异度最高25%"),
        ("中位数差值", f"{low_sim-high_sim:.3f}", "差距较小，路线仍高度重叠"),
    ], st), Spacer(1, 5*mm)]
    pair_rows = [["类型", "公司A", "公司B", "财务差异度", "AI布局相似度"]]
    for row in finance_summary["高财务差异但AI布局相似_TOP5"][:3]:
        pair_rows.append(["财务差异大 / AI相似", row["公司A"], row["公司B"], f"{row['财务差异度']:.3f}", f"{row['AI技术布局相似度']:.3f}"])
    for row in finance_summary["低财务差异但AI布局不同_TOP5"][:3]:
        pair_rows.append(["财务相近 / AI不同", row["公司A"], row["公司B"], f"{row['财务差异度']:.3f}", f"{row['AI技术布局相似度']:.3f}"])
    story.append(make_table(pair_rows, [45*mm, 30*mm, 30*mm, 34*mm, 36*mm], font_size=6.8))
    story += [Spacer(1, 4*mm), p("共同点：六个财务分组的主技术方向众数均为“基础模型与算法”，表明不同规模和盈利状态的公司都把模型、算法、OCR/NLP等能力视为共同底座。差异点：中型公司AI招聘占比中位数最高（14.7%），亏损组的AI核心词密度和AI招聘占比也高于高盈利组；这更可能反映转型压力、业务结构或披露策略，不能解释为AI投入导致亏损。", st),
              callout("结论：财务资源影响投入能力，但细分赛道、产品形态和客户场景更能解释AI路线。比较公司时应同时看财务画像与技术方向，不能只按资产或利润排名。", st), PageBreak()]

    # 13 knowledge graph
    story += section_title("13", "AI产品线知识图谱", st, "COMPANY → TECHNOLOGY → KEYWORD")
    graph_path = FIGURES / "knowledge_graph.png"
    if graph_path.exists():
        story.append(Image(str(black_white_figure(graph_path)), width=CONTENT_W, height=101 * mm))
    story += [Spacer(1, 2*mm), p("图4　高AI密度公司—技术方向—代表关键词三层图谱（从完整图谱中筛选重点节点）", st, "small"),
              p("完整CSV图谱由公司节点、技术方向节点和关键词节点构成：公司与方向之间的边权为该方向词项命中次数，方向与关键词之间的边权为词项频次。图中可观察到基础模型与算法、大模型与智能交互、数据与知识工程、工程平台与信创四类高频路径。", st),
              p("该图谱的价值不在于宣称某公司一定拥有某产品，而在于把长文本转换成可核查的关系候选。正式投研或尽调时，应回到原文段落和公司官网逐条确认。", st),
              callout("仓库同时输出 knowledge_graph_nodes.csv、knowledge_graph_edges.csv、knowledge_graph.dot、SVG与PNG，可进一步在Gephi或Neo4j中扩展。", st), PageBreak()]

    # company financial and AI evidence table 1
    story += section_title("附表A", "30家公司财务与AI核心指标（1/2）", st, "COMPANY EVIDENCE TABLE")
    c1 = finance_ai.sort_values("股票代码").iloc[:15]
    rows = [["代码", "简称", "总资产", "营收", "归母利润", "净利率", "AI密度", "主技术方向"]]
    for _, r in c1.iterrows():
        rows.append([r["股票代码"], r["股票简称"], f"{r['总资产_亿元']:.1f}", f"{r['营业收入_亿元']:.1f}",
                     f"{r['归母净利润_亿元']:.2f}", f"{r['净利率']:.1%}",
                     f"{r['AI核心词密度_每万字']:.1f}", r["主技术方向"]])
    story.append(make_table(rows, [18*mm, 21*mm, 20*mm, 19*mm, 21*mm, 18*mm, 18*mm, 40*mm], font_size=6.3))
    story += [Spacer(1, 4*mm), p("注：财务金额单位为亿元；归母利润为负表示亏损；AI密度为年度MD&A每万字核心AI词命中次数。", st, "small"), PageBreak()]

    # company financial and AI evidence table 2
    story += section_title("附表A", "30家公司财务与AI核心指标（2/2）", st, "COMPANY EVIDENCE TABLE")
    c2 = finance_ai.sort_values("股票代码").iloc[15:]
    rows = [["代码", "简称", "总资产", "营收", "归母利润", "净利率", "AI密度", "主技术方向"]]
    for _, r in c2.iterrows():
        rows.append([r["股票代码"], r["股票简称"], f"{r['总资产_亿元']:.1f}", f"{r['营业收入_亿元']:.1f}",
                     f"{r['归母净利润_亿元']:.2f}", f"{r['净利率']:.1%}",
                     f"{r['AI核心词密度_每万字']:.1f}", r["主技术方向"]])
    story.append(make_table(rows, [18*mm, 21*mm, 20*mm, 19*mm, 21*mm, 18*mm, 18*mm, 40*mm], font_size=6.3))
    story += [Spacer(1, 4*mm), p("资产总额反推值保留于results/公司财务与AI布局对比.csv，并附原文或表格来源；对精确财务估值应回到审计财务报表。", st, "small"), PageBreak()]

    # 14 recruitment overview
    story += section_title("14", "2025年招聘需求全景", st, "TALENT DEMAND OVERVIEW")
    story.append(metric_row([
        ("去重岗位", f"{rec['rows']:,}条", "来自8,788条原始记录"),
        ("AI核心岗位", f"{rec['ai_rows']:,}条", f"占全部岗位 {rec['ai_rate']:.2%}"),
        ("月薪中位区间", "1.0—1.5万元", "按最低/最高月薪分别取中位数"),
    ], st))
    cats = rec["job_categories"]
    story += [Spacer(1, 6*mm), grouped_bar_chart(
        [x["岗位类别"] for x in cats],
        [("岗位占比", [x["占比"] for x in cats], BLUE), ("类别内AI相关占比", [x["AI相关占比"] for x in cats], ORANGE)],
        percent=True,
    ), p("图5　岗位类别结构与类别内AI相关占比", st, "small"),
              p("数据工程/分析（27.78%）与软件开发（24.33%）构成招聘主体；AI/算法类占14.69%，但其内部AI相关占比达到87.76%。这表明“AI人才需求”主要集中在明确算法岗位，而普通开发岗位中的核心AI技术栈命中较少。", st),
              callout("岗位记录数不是招聘人数：原始数据中招聘人数缺失较多，使用记录数更稳健，但可能低估批量招聘岗位。", st), PageBreak()]

    # 15 categories detail
    story += section_title("15", "岗位类别、薪资与AI浓度", st, "ROLE MIX")
    rows = [["岗位类别", "岗位数", "占比", "AI占比", "最低薪资中位", "最高薪资中位"]]
    for x in cats:
        rows.append([x["岗位类别"], x["岗位数"], f"{x['占比']:.2%}", f"{x['AI相关占比']:.2%}",
                     f"{x['最低月薪中位数']/1000:.1f}k", f"{x['最高月薪中位数']/1000:.1f}k"])
    story.append(make_table(rows, [39*mm, 23*mm, 25*mm, 25*mm, 31*mm, 31*mm], font_size=7.4))
    story += [Spacer(1, 6*mm), p("薪资观察", st, "h2"),
              p("AI/算法岗位薪资中位区间约13k—19k，为主要类别中最高；软件开发约11k—16k，数据工程/分析约11k—15k。销售/客户与其他类的中位下限约6k。薪资受城市、经验、雇佣主体和数据来源影响，不能仅凭类别推断个人报价。", st),
              p("招聘类别由职位名称与描述规则归并，属于分析标签，并非企业官方岗位族。对处于边界的“数据开发/算法工程/模型应用”等职位，AI相关标记与类别标签可同时存在。", st), PageBreak()]

    # 16 skills
    story += section_title("16", "技能、学历与经验画像", st, "SKILL STACK")
    top_skills = skills.head(15)
    story.append(hbar_chart(top_skills["skill"].tolist(), top_skills["count"].astype(float).tolist(), height=82*mm))
    story += [Spacer(1, 2*mm), p("图6　职位描述中出现次数最高的15项技能/能力词", st, "small")]
    edu = rec["education"][:6]
    exp = rec["experience"][:6]
    two = make_table(
        [["学历要求", "岗位数", "经验要求", "岗位数"]] +
        [[edu[i]["value"] or "空值", edu[i]["count"], exp[i]["value"], exp[i]["count"]] for i in range(6)],
        [46*mm, 26*mm, 55*mm, 28*mm], font_size=7.6,
    )
    story.append(two)
    story += [Spacer(1, 4*mm), p("沟通、团队、责任心与协作等软能力高频出现；技术栈以Java、SQL、MySQL、Spring、Oracle、Linux为主，Python出现831次。学历以本科为主（5,156条），经验集中在3—5年（2,266条）。岗位竞争力因此不是“会不会用AI”的单变量，而是工程能力、金融业务理解与协同能力的组合。", st), PageBreak()]

    # 17 cities and relation
    story += section_title("17", "城市分布与组织雇佣关系", st, "WHERE THE JOBS ARE")
    cities = rec["top_cities"][:10]
    story.append(hbar_chart([x["city"] for x in cities], [x["count"] for x in cities], height=78*mm))
    story += [Spacer(1, 2*mm), p("图7　2025年招聘岗位前10城市", st, "small"),
              p("北京以1,535条岗位记录居首，随后是上海、广州、深圳、南京与杭州。金融机构总部、科技公司研发中心和交付基地共同塑造城市分布。对于求职者，城市选择会改变可获得的岗位族、薪资和客户现场要求。", st),
              p("原始数据包含“上市公司本身/上市公司子公司”等雇佣关系。许多高招聘量岗位来自子公司或交付主体，因此不能把全部招聘直接等同于上市公司母体扩张。公司比较表保留了主要雇佣关系字段。", st),
              callout("实践建议：将城市×岗位类别×经验要求组成三维筛选，再叠加AI技术栈与薪资区间，比只搜索“金融科技”关键词更有效。", st), PageBreak()]

    # 18 Prompt design
    story += section_title("18", "三套Prompt设计与迭代逻辑", st, "PROMPT ENGINEERING")
    prows = [
        ["版本", "核心策略", "主要优点", "暴露问题"],
        ["v1.0", "一句话自由抽取", "成本低、容易上手", "格式漂移、字段推断、不支持批处理"],
        ["v2.0", "角色+JSON Schema+禁止猜测", "结构稳定、可校验", "技能边界仍可能不一致"],
        ["v3.0", "Schema+少样本+字段证据+自检", "技能F1与一致性最佳", "Prompt更长、需维护样例"],
    ]
    story.append(make_table(prows, [22*mm, 54*mm, 49*mm, 50*mm], font_size=7.5))
    story += [Spacer(1, 6*mm), p("目标输出字段", st, "h2"),
              p("职位名称、薪资下限/上限、工作地点、硬技能、软技能、学历要求、经验要求、AI相关技术栈、是否AI相关、字段证据与缺失标记。v2.0开始明确：原文没有的信息返回null或空数组，不得根据常识补写；薪资统一为元/月；所有输出必须通过JSON Schema。", st),
              p("v3.0加入正反例与自检清单：区分Java/数据库等通用技术和大模型/机器学习等核心AI技术；核对薪资上下限；不得把公司业务介绍当成职位要求；对表述扰动后的同义文本保持字段一致。", st),
              callout("完整Prompt原文、JSON Schema、样例与评估记录见《Prompt设计文档.md》和仓库 prompts/。", st), PageBreak()]

    # 19 prompt metrics
    story += section_title("19", "Prompt输出质量与稳定性", st, "36-SAMPLE OFFLINE CONTRACT TEST")
    labels = prompt["Prompt版本"].tolist()
    story.append(grouped_bar_chart(
        labels,
        [("核心字段准确率", prompt["核心字段准确率"].astype(float).tolist(), BLUE),
         ("JSON有效率", prompt["JSON有效率"].astype(float).tolist(), GREEN),
         ("技能F1", prompt["技能F1"].astype(float).tolist(), ORANGE)],
        percent=True,
    ))
    story += [Spacer(1, 2*mm), p("图8　三版Prompt的离线抽取契约指标", st, "small")]
    rows = [["版本", "样本", "字段准确率", "不一致率", "JSON有效率", "技能F1", "稳定率", "时间(ms)"]]
    for _, r in prompt.iterrows():
        rows.append([r["Prompt版本"], int(r["样本数"]), f"{r['核心字段准确率']:.1%}", f"{r['不一致率_幻觉代理']:.2%}",
                     f"{r['JSON有效率']:.1%}", f"{r['技能F1']:.2%}", f"{r['扰动稳定率']:.1%}", f"{r['离线运行时间毫秒']:.2f}"])
    story.append(make_table(rows, [18*mm, 16*mm, 27*mm, 26*mm, 25*mm, 22*mm, 20*mm, 21*mm], font_size=6.8))
    story += [Spacer(1, 4*mm), callout("实验性质必须如实理解：这是离线提示契约与抽取逻辑验证，不是对某个在线大语言模型API的性能基准。", st, LIGHT),
              p("离线评估使用36条分层样本，覆盖九类岗位，并对文本空格、标点等轻微扰动测试稳定性。v1.0故意模拟自由文本输出，因而JSON有效率为0；v2.0和v3.0通过Schema约束达到100%。后续可接入本地开源生成模型，在同一测试集上追加多次采样、人工盲评与置信区间。", st), PageBreak()]

    # 20 risk
    story += section_title("20", "AI替代风险量化评估", st, "TASK EXPOSURE, NOT JOB EXTINCTION")
    risk_sorted = risk.sort_values("AI替代风险分", ascending=False)
    palette = [RED if v >= 60 else ORANGE if v >= 45 else GREEN for v in risk_sorted["AI替代风险分"]]
    story.append(hbar_chart(risk_sorted["岗位类别"].tolist(), risk_sorted["AI替代风险分"].astype(float).tolist(), max_value=100, palette=palette))
    story += [Spacer(1, 2*mm), p("图9　九类岗位AI替代风险分（0—100）", st, "small"),
              p("量表由常规性、结构化程度、复杂判断、人际互动和合规责任五维构成：风险分 = 0.30×常规性 + 0.25×结构化程度 + 0.15×(100−复杂判断) + 0.15×(100−人际互动) + 0.15×(100−合规责任)。前两项提高风险，后三项体现人类比较优势。", st),
              p("测试/质量最高（65.2），主要因为用例生成、回归测试与缺陷归类较结构化；产品/项目最低（26.4），因为跨部门协调、需求权衡与责任承担难以完全自动化。AI/算法岗位风险较低（35.0），但其中代码生成、文档和实验自动化会被显著增强。", st),
              callout("风险评分为基于岗位任务特征的规则模型，适用于比较和讨论，不应被用作裁员或个人职业决定的唯一依据。", st), PageBreak()]

    # 21 role comparison table
    story += section_title("附表B", "岗位替代风险量表明细", st, "FIVE-DIMENSION RUBRIC")
    rows = [["岗位类别", "岗位数", "常规性", "结构化", "复杂判断", "人际互动", "合规责任", "风险分", "判断"]]
    for _, r in risk_sorted.iterrows():
        rows.append([r["岗位类别"], int(r["岗位数"]), int(r["常规性"]), int(r["结构化程度"]), int(r["复杂判断"]),
                     int(r["人际互动"]), int(r["合规责任"]), f"{r['AI替代风险分']:.1f}", r["判断"]])
    story.append(make_table(rows, [31*mm, 18*mm, 18*mm, 19*mm, 21*mm, 20*mm, 20*mm, 17*mm, 16*mm], font_size=6.7))
    story += [Spacer(1, 7*mm), p("最容易被替代的任务，而非岗位", st, "h2"),
              p("模板化测试用例生成、结构化数据核对、标准报表撰写、常规SQL生成、FAQ与初步材料检查具备高自动化潜力。最难替代的是需要责任签署、利益相关者沟通、例外判断、客户信任和跨域权衡的任务。", st),
              p("因此职业策略应从“避免AI”转向“重构任务组合”：把高常规任务交给机器，把更多时间投入到问题定义、业务判断、风险负责和协同沟通。", st), PageBreak()]

    # 22 human AI workflow
    story += section_title("21", "风控专员的人机协同流程", st, "HUMAN + AI OPERATING MODEL")
    rows = [["阶段", "AI职责", "人类职责", "控制点"]]
    for row in [
        ["1. 数据接入", "抽取客户、交易与外部信息；完成格式检查", "确认授权范围与数据目的", "最小必要、访问日志"],
        ["2. 初筛", "异常检测、相似案例检索、规则命中", "设置阈值并识别数据偏差", "模型版本与阈值留痕"],
        ["3. 分析", "生成风险摘要、证据链与反例", "核实关键事实、补充场景信息", "所有结论可追溯原始证据"],
        ["4. 决策", "给出建议等级与不确定性", "对高风险/例外案件最终裁决", "禁止模型自动拒绝重大申请"],
        ["5. 复核", "监测漂移、误报、群体差异", "复盘投诉与重大偏差", "定期验证与公平性审计"],
        ["6. 反馈", "沉淀已确认标签与新规则候选", "审批规则变更和再训练数据", "双人复核、可回滚"],
    ]:
        rows.append(row)
    story.append(make_table(rows, [23*mm, 57*mm, 56*mm, 39*mm], font_size=7.1))
    story += [Spacer(1, 6*mm), p("协同原则", st, "h2")]
    for item in [
        "AI负责高频、可重复、可验证的信息处理；人类负责目标、边界、例外与责任。",
        "模型必须展示证据、不确定性和反例，不能只给单一风险分。",
        "高风险决定保留人工复核与申诉通道；反馈数据在进入训练前完成脱敏和审批。",
    ]:
        story.append(p(f"• {item}", st))
    story.append(callout("人机协同的核心不是“机器先做、人类盖章”，而是让人类拥有充分证据、真实否决权和可追责的决策记录。", st))
    story.append(PageBreak())

    # 23 career recommendations
    story += section_title("22", "面向金融专业大学生的职业建议", st, "CAREER ACTIONS")
    recs = [
        ["01", "形成“T型能力栈", "纵向深耕一个金融场景（风控、财务分析、投研或合规），横向掌握SQL、Python、数据可视化与Prompt评估。"],
        ["02", "把AI使用变成可审计作品", "作品集不仅展示结果，还展示数据字典、提示词版本、错误案例、评估指标和复现文档。"],
        ["03", "强化证据与合规能力", "学会验证模型来源、处理隐私、识别偏差、保留审计链；金融机构更需要“能负责的AI使用者”。"],
        ["04", "优先选择协同密集型任务", "主动参与需求澄清、跨部门沟通、客户访谈和例外处置，减少只执行模板化流程的工作占比。"],
        ["05", "建立持续学习机制", "每季度更新一个项目：数据分析、模型评估、行业研究或自动化工作流，并记录量化改进。"],
    ]
    for no, title, desc in recs:
        t = Table([[Paragraph(no, ParagraphStyle("No", fontName="CN-Bold", fontSize=22, textColor=BLUE)),
                    p(f"<b>{title}</b><br/>{desc}", st, "body")]], colWidths=[18*mm, CONTENT_W-18*mm])
        t.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "TOP"), ("LINEBELOW", (0,0), (-1,-1), 0.4, GRID),
                               ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 7)]))
        story.append(t)
    story += [Spacer(1, 5*mm), callout("从本样本看，Java/SQL/数据库等工程基础仍是需求主体，AI能力应叠加在可靠的软件与金融业务能力之上。", st), PageBreak()]

    # 24 limitations and next steps
    story += section_title("23", "局限性、稳健性与后续升级", st, "WHAT THE RESULTS DO NOT CLAIM")
    lrows = [["局限", "影响", "后续改进"]]
    for row in [
        ["资产总额部分为反推", "26家公司受资产占比四舍五入影响", "接入审计财务表的精确期末值"],
        ["公司官网产品页未提供", "图谱来自MD&A披露，可能遗漏产品", "抓取官网并做来源交叉验证"],
        ["2026仅两个月", "年度总量不可比", "待全年数据齐备后重跑"],
        ["招聘平台与去重偏差", "岗位记录数不等于实际招聘人数", "使用职位ID、发布时间与企业确认数据"],
        ["模型量化与短窗口", "q8压缩和108字分块可能损失细节", "用全精度模型并比较不同窗口长度"],
        ["Prompt为离线验证", "不能代表实际LLM性能", "连接模型API，做多温度、多轮与人工盲评"],
        ["替代风险为规则评分", "不代表真实就业因果", "加入专家标注、任务级跟踪与敏感性分析"],
    ]:
        lrows.append(row)
    story.append(make_table(lrows, [45*mm, 63*mm, 67*mm], font_size=7.3))
    story += [Spacer(1, 6*mm), p("稳健性检查", st, "h2"),
              p("代码对股票代码覆盖、日期解析、薪资上下限、公司数量、章节数量和向量形状设置断言；90个章节全部保留提取方式、命中词和文本SHA256；聚类随机种子固定；所有图表均从结果文件读取而不是手工填写。", st),
              p("最值得优先升级的是“全精度模型对照+官网产品证据+审计财务表精确值”。这三项补齐后，可进一步检验量化误差，并将当前课程项目升级为更接近产业研究的证据系统。", st), PageBreak()]

    # 25 conclusion
    story += section_title("结　论", "从技术叙事走向人才与治理证据", st, "SYNTHESIS")
    story.append(metric_row([
        ("章节语义", "90组", "30家公司×业务/竞争力/研发"),
        ("人才动作", "13.59%", "2025年岗位中核心AI相关占比"),
        ("协同重点", "人类负责边界", "机器负责规模化处理与证据整理"),
    ], st))
    story += [Spacer(1, 7*mm), p("本项目的主要贡献不是单一排名，而是把上市公司文本、财务画像和招聘数据连接成一条可复查的证据链。公司层面，预训练MiniLM模型显示核心竞争力章节同质性最高、研发投入差异最大；资产规模与AI核心词密度相关仅-0.045，财务差异较大公司对的AI布局相似度中位数仍达0.852，这意味着规模和盈利不能单独解释技术路线；年报AI表达与招聘动作也不总是同步。岗位层面，AI/算法需求已经形成明确岗位族，但工程基础、金融业务和软技能仍是多数职位的共同底座。", st),
              p("Prompt实验表明，稳定性主要来自可执行的输出契约：Schema、缺失值规则、证据字段、少样本和自检，比“请仔细分析”更有效。未来连接真实模型时，应继续以可验证字段和错误案例为中心，而不是仅比较主观流畅度。", st),
              p("对学生而言，最稳健的路线是成为“懂金融问题、会处理数据、能评估AI、愿意对结果负责”的复合型人才。对企业而言，最有价值的人机协同不是简单压缩人员，而是提高证据质量、决策速度和风险可控性。", st),
              callout("一句话总结：AI金融科技竞争力 = 可落地的技术表达 × 匹配的人才动作 × 可审计的人机协同。", st), PageBreak()]

    # 26 references
    story += section_title("参考资料", "数据、方法与复现依据", st, "REFERENCES & REPRODUCIBILITY")
    refs = [
        "课程作业要求：《数字金融模拟实训—暑期实践课程作业》，题目“AI金融科技上市公司的业务布局与人才需求分析”。",
        "用户提供：30家公司管理层讨论与分析.zip（2025年半年度、年度MD&A文本，共60份）。",
        "用户提供：30家企业招聘数据2024.xlsx；2025年上市公司招聘信息.xlsx；26年20家企业招聘信息汇总.xlsx。",
        "Sentence-Transformers：paraphrase-multilingual-MiniLM-L12-v2模型卡，https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2。",
        "Transformers.js：浏览器本地预训练模型推理文档，https://huggingface.co/docs/transformers.js/pipelines。",
        "Xenova：MiniLM多语言模型的Transformers.js兼容量化ONNX版本，https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2。",
        "Salton, G. & Buckley, C. (1988). Term-weighting approaches in automatic text retrieval. Information Processing & Management.",
        "Deerwester, S. et al. (1990). Indexing by latent semantic analysis. Journal of the American Society for Information Science.",
        "仓库结果：预训练嵌入_分析摘要.json、公司财务与AI布局对比.csv、公司财务差异与AI布局配对.csv、analysis_summary.json、prompt_metrics.csv。",
    ]
    for i, ref in enumerate(refs, 1):
        story.append(p(f"[{i}] {ref}", st))
    story += [Spacer(1, 7*mm), p("复现环境", st, "h2"),
              make_table([
                  ["项目", "内容"],
                  ["Python", "3.11+；pandas、numpy、openpyxl、reportlab、Pillow"],
                  ["预训练模型", "paraphrase-multilingual-MiniLM-L12-v2；384维；Apache-2.0"],
                  ["本地推理", "Transformers.js 3.8.1；q8量化ONNX；浏览器WASM；无计费API"],
                  ["入口", "中文脚本06生成预训练向量；中文脚本07提取财务指标并比较AI布局"],
                  ["随机性", "SVD为确定性计算；公司四组聚类固定种子20260731"],
                  ["输出", "processed/为清洗数据，results/为指标，figures/为图谱与图片"],
              ], [37*mm, 138*mm], font_size=7.7),
              Spacer(1, 6*mm), callout("提交前检查：替换学号与姓名；确认PDF不少于15页；打开PPT检查字体；按“学号+姓名”重命名文件夹与压缩包；每位组员分别提交PDF。", st, LIGHT)]

    output.parent.mkdir(parents=True, exist_ok=True)
    doc = ReportDoc(str(output))
    doc.build(story)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build_report(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
