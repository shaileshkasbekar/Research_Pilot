"""PDF export of a final report using ReportLab (pure Python, works on Windows/Linux/Docker).

Inline citations [n] become clickable links to the source URL, and the
reference list contains clickable URLs.
"""
import io
import re
from xml.sax.saxutils import escape as _xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.agents.citation_validator import CITATION_RE

BRAND = colors.HexColor("#4338ca")

# The PDF base fonts lack some Unicode characters that LLMs like to use (e.g. the
# non-breaking hyphen U+2011), which would render as gaps. Map them to safe equivalents.
_PDF_CHAR_MAP = str.maketrans(
    {
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-",
        "\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u2009": " ", "\u200a": " ",
        "\u200b": "", "\u2060": "", "\ufeff": "",
        # Math symbols and sub/superscripts are missing from the base fonts (CO₂ -> CO2, ≥ -> >=).
        "\u2264": "<=", "\u2265": ">=", "\u2248": "~", "\u2260": "!=", "\u2243": "~", "\u223c": "~",
        "\u2192": "->", "\u2190": "<-", "\u2194": "<->", "\u00b1": "+/-", "\u2032": "'", "\u2033": '"',
        **{chr(0x2080 + i): str(i) for i in range(10)},
        **{"\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3"},
        **{chr(0x2074 + i - 4): str(i) for i in range(4, 10)},
    }
)


def escape(text: str, entities: dict | None = None) -> str:
    """Normalize characters the PDF fonts cannot draw, then XML-escape for ReportLab markup."""
    return _xml_escape((text or "").translate(_PDF_CHAR_MAP), entities or {})


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontSize=20, leading=24, textColor=BRAND, spaceAfter=6),
        "meta": ParagraphStyle("m", parent=base["Normal"], fontSize=9, textColor=colors.grey, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontSize=15, textColor=BRAND, spaceBefore=14, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontSize=10, leading=14.5, spaceAfter=6),
        "small": ParagraphStyle("s", parent=base["BodyText"], fontSize=8.5, leading=11),
    }


def _rich(text: str, urls: dict[int, str]) -> str:
    """Escape text for ReportLab markup, then turn [n] into links and **bold** into <b>."""
    text = escape(text or "")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)

    def link(m: re.Match) -> str:
        parts = []
        for n in m.group(1).split(","):
            num = int(n)
            url = urls.get(num)
            parts.append(f'<link href="{escape(url, {chr(34): "&quot;"})}" color="#4338ca">{num}</link>' if url else str(num))
        return "[" + ", ".join(parts) + "]"

    return CITATION_RE.sub(link, text)


def _blocks(text: str, urls: dict[int, str], st) -> list:
    """Paragraphs separated by blank lines; lines starting with '- ' become bullet lists."""
    flow = []
    for block in (text or "").split("\n\n"):
        lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        bullets = [ln[2:] for ln in lines if ln.startswith(("- ", "* "))]
        if bullets and len(bullets) == len(lines):
            flow.append(
                ListFlowable(
                    [ListItem(Paragraph(_rich(b, urls), st["body"]), leftIndent=12) for b in bullets],
                    bulletType="bullet",
                    leftIndent=12,
                )
            )
        else:
            flow.append(Paragraph(_rich(" ".join(lines), urls), st["body"]))
    return flow


def _bullets(items: list[str], st) -> list:
    if not items:
        return []
    return [
        ListFlowable(
            [ListItem(Paragraph(escape(i), st["body"]), leftIndent=12) for i in items], bulletType="bullet", leftIndent=12
        )
    ]


def render_report_pdf(report: dict) -> bytes:
    st = _styles()
    urls = {r["number"]: r["url"] for r in report.get("references", []) + report.get("other_sources", [])}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title=report.get("title", "Research report"), author="ResearchPilot",
    )
    story = [
        Paragraph(escape(report["title"]), st["title"]),
        Paragraph(
            escape(f"Depth: {report.get('depth', '')}  •  Generated {report.get('generated_at', '')[:10]}  •  ResearchPilot"),
            st["meta"],
        ),
        Spacer(1, 12),
    ]

    def section(title: str, text: str) -> None:
        if text and text.strip():
            story.append(Paragraph(escape(title), st["h1"]))
            story.extend(_blocks(text, urls, st))

    changes = report.get("changes")
    if changes:
        story.append(Paragraph(f"What Changed Since Version {changes.get('previous_version')}", st["h1"]))
        if changes.get("follow_up_questions"):
            story.append(Paragraph("Follow-up questions investigated:", st["body"]))
            story.extend(_bullets(changes["follow_up_questions"], st))
        story.extend(_bullets(changes.get("lines", []), st))

    section("Executive Summary", report.get("executive_summary", ""))
    section("Introduction", report.get("introduction", ""))
    section("Methodology", report.get("methodology", ""))
    if report.get("research_questions"):
        story.append(Paragraph("Research Questions", st["h2"]))
        story.extend(_bullets(report["research_questions"], st))

    story.append(Paragraph("Findings", st["h1"]))
    for f in report.get("findings", []):
        story.append(Paragraph(escape(f["heading"]), st["h2"]))
        story.extend(_blocks(f["content"], urls, st))
    section("Discussion", report.get("discussion", ""))

    table = report.get("comparison_table")
    if table and table.get("rows"):
        story.append(Paragraph(escape(table.get("title") or "Comparison"), st["h1"]))
        ncols = len(table["columns"])
        data = [[Paragraph(f"<b>{escape(c)}</b>", st["small"]) for c in table["columns"]]]
        for row in table["rows"]:
            cells = (row + [""] * ncols)[:ncols]
            data.append([Paragraph(_rich(str(c), urls), st["small"]) for c in cells])
        t = Table(data, colWidths=[doc.width / ncols] * ncols, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c7d2fe")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(t)

    if report.get("contradictions"):
        story.append(Paragraph("Contradictory Findings", st["h1"]))
        for c in report["contradictions"]:
            refs = ", ".join(str(n) for n in c.get("source_ids", []))
            story.append(Paragraph(_rich(f"**{c['topic']}**" + (f" [{refs}]" if refs else ""), urls), st["body"]))
            story.extend(_blocks(c["description"], urls, st))
            if c.get("possible_explanation"):
                story.append(Paragraph(_rich(f"*Possible explanation:* {c['possible_explanation']}", urls), st["body"]))

    persp = report.get("perspectives") or {}
    views = [(n, persp.get(n) or {}) for n in ("technical", "business", "ethical", "critical")]
    if any(v.get("summary") or v.get("key_points") for _, v in views):
        story.append(Paragraph("Multi-Perspective Analysis", st["h1"]))
        for name, view in views:
            if not (view.get("summary") or view.get("key_points")):
                continue
            story.append(Paragraph(escape(f"{name.title()} perspective (evidence: {view.get('confidence', 'low')})"), st["h2"]))
            story.extend(_blocks(view.get("summary", ""), urls, st))
            story.extend(_blocks("\n".join(f"- {k}" for k in view.get("key_points", [])), urls, st))
        for label, key in (("Where perspectives agree", "agreements"), ("Tensions and trade-offs", "disagreements")):
            if persp.get(key):
                story.append(Paragraph(label, st["h2"]))
                story.extend(_blocks("\n".join(f"- {x}" for x in persp[key]), urls, st))

    if report.get("research_gaps"):
        story.append(Paragraph("Research Gaps", st["h1"]))
        story.extend(_bullets(report["research_gaps"], st))
    coverage = (report.get("gap_analysis") or {}).get("questions") or []
    if coverage:
        story.append(Paragraph("Evidence Coverage by Research Question", st["h2"]))
        data = [[Paragraph(f"<b>{h}</b>", st["small"]) for h in ("Question", "Claims", "Supported", "Contradicted", "Coverage")]]
        for q in coverage:
            data.append([Paragraph(escape(q["question"]), st["small"])] + [
                Paragraph(escape(str(q[k])), st["small"]) for k in ("claims", "supported", "contradicted", "coverage")
            ])
        t = Table(data, colWidths=[doc.width * 0.44] + [doc.width * 0.14] * 4, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c7d2fe")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(t)
    section("Limitations", report.get("limitations", ""))
    story.extend(_bullets(report.get("automatic_limitations", []), st))
    section("Conclusion", report.get("conclusion", ""))
    if report.get("follow_up_questions"):
        story.append(Paragraph("Suggested Follow-up Questions", st["h1"]))
        story.extend(_bullets(report["follow_up_questions"], st))

    story.append(Paragraph("References", st["h1"]))
    for r in report.get("references", []):
        date = f" ({escape(r['published_date'])})" if r.get("published_date") else ""
        url = escape(r["url"], {'"': "&quot;"})
        story.append(
            Paragraph(
                f"[{r['number']}] {escape(r['title'])} — {escape(r['domain'])}{date}. "
                f'<link href="{url}" color="#4338ca">{escape(r["url"])}</link>',
                st["small"],
            )
        )
        story.append(Spacer(1, 3))

    doc.build(story)
    return buf.getvalue()
