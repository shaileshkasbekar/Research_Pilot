"""Word (.docx) export of a final report, built with python-docx.

Same content and order as the PDF export. Inline [n] citations are kept as text
and every reference is listed with its URL at the end.
"""
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

BRAND = RGBColor(0x43, 0x38, 0xCA)
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _t(text) -> str:
    """python-docx rejects XML control characters; strip them."""
    return _CTRL.sub("", str(text or ""))


def _rich_paragraph(doc, text: str, style: str | None = None) -> None:
    """Paragraph with **bold** and *italic* runs."""
    p = doc.add_paragraph(style=style)
    for part in re.split(r"(\*\*.+?\*\*|\*.+?\*)", _t(text)):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            p.add_run(part[2:-2]).bold = True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            p.add_run(part[1:-1]).italic = True
        else:
            p.add_run(part)


def _blocks(doc, text: str) -> None:
    for block in (text or "").split("\n\n"):
        lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        if all(ln.startswith(("- ", "* ")) for ln in lines):
            for ln in lines:
                _rich_paragraph(doc, ln[2:], "List Bullet")
        else:
            _rich_paragraph(doc, " ".join(lines))


def _heading(doc, text: str, level: int = 1) -> None:
    h = doc.add_heading(_t(text), level=level)
    for run in h.runs:
        run.font.color.rgb = BRAND


def _bullets(doc, items) -> None:
    for item in items or []:
        _rich_paragraph(doc, item, "List Bullet")


def _table(doc, header: list[str], rows: list[list]) -> None:
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Light Grid Accent 1"
    for cell, title in zip(table.rows[0].cells, header):
        cell.text = _t(title)
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate((list(row) + [""] * len(header))[: len(header)]):
            cells[i].text = _t(value)


def render_report_docx(report: dict) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.core_properties.title = _t(report.get("title", "Research report"))[:250]
    doc.core_properties.author = "ResearchPilot"

    title = doc.add_heading(_t(report.get("title", "Research report")), level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta = doc.add_paragraph(
        _t(f"Depth: {report.get('depth', '')}  •  Generated {str(report.get('generated_at', ''))[:10]}  •  ResearchPilot")
    )
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER

    changes = report.get("changes")
    if changes:
        _heading(doc, f"What Changed Since Version {changes.get('previous_version')}")
        _bullets(doc, [f"Follow-up question: {q}" for q in changes.get("follow_up_questions", [])])
        _bullets(doc, changes.get("lines", []))

    for label, key in (("Executive Summary", "executive_summary"), ("Introduction", "introduction"), ("Methodology", "methodology")):
        if report.get(key):
            _heading(doc, label)
            _blocks(doc, report[key])
    if report.get("research_questions"):
        _heading(doc, "Research Questions", 2)
        _bullets(doc, report["research_questions"])

    _heading(doc, "Findings")
    for f in report.get("findings", []):
        _heading(doc, f["heading"], 2)
        _blocks(doc, f["content"])
    if report.get("discussion"):
        _heading(doc, "Discussion")
        _blocks(doc, report["discussion"])

    table = report.get("comparison_table")
    if table and table.get("rows"):
        _heading(doc, table.get("title") or "Comparison")
        _table(doc, table["columns"], table["rows"])

    if report.get("contradictions"):
        _heading(doc, "Contradictory Findings")
        for c in report["contradictions"]:
            refs = ", ".join(str(n) for n in c.get("source_ids", []))
            _rich_paragraph(doc, f"**{c['topic']}**" + (f" [{refs}]" if refs else ""))
            _blocks(doc, c["description"])
            if c.get("possible_explanation"):
                _rich_paragraph(doc, f"*Possible explanation:* {c['possible_explanation']}")

    persp = report.get("perspectives") or {}
    views = [(n, persp.get(n) or {}) for n in ("technical", "business", "ethical", "critical")]
    if any(v.get("summary") or v.get("key_points") for _, v in views):
        _heading(doc, "Multi-Perspective Analysis")
        for name, view in views:
            if view.get("summary") or view.get("key_points"):
                _heading(doc, f"{name.title()} perspective (evidence: {view.get('confidence', 'low')})", 2)
                _blocks(doc, view.get("summary", ""))
                _bullets(doc, view.get("key_points", []))
        if persp.get("agreements"):
            _heading(doc, "Where perspectives agree", 3)
            _bullets(doc, persp["agreements"])
        if persp.get("disagreements"):
            _heading(doc, "Tensions and trade-offs", 3)
            _bullets(doc, persp["disagreements"])

    if report.get("research_gaps"):
        _heading(doc, "Research Gaps")
        _bullets(doc, report["research_gaps"])
    coverage = (report.get("gap_analysis") or {}).get("questions") or []
    if coverage:
        _heading(doc, "Evidence Coverage by Research Question", 2)
        _table(
            doc,
            ["Question", "Claims", "Supported", "Contradicted", "Coverage"],
            [[q["question"], q["claims"], q["supported"], q["contradicted"], q["coverage"]] for q in coverage],
        )

    if report.get("limitations") or report.get("automatic_limitations"):
        _heading(doc, "Limitations")
        _blocks(doc, report.get("limitations", ""))
        _bullets(doc, report.get("automatic_limitations", []))
    if report.get("conclusion"):
        _heading(doc, "Conclusion")
        _blocks(doc, report["conclusion"])
    if report.get("follow_up_questions"):
        _heading(doc, "Suggested Follow-up Questions")
        _bullets(doc, report["follow_up_questions"])

    _heading(doc, "References")
    for r in report.get("references", []):
        date = f" ({r['published_date']})" if r.get("published_date") else ""
        p = doc.add_paragraph()
        p.add_run(_t(f"[{r['number']}] {r['title']} — {r['domain']}{date}. "))
        url = p.add_run(_t(r["url"]))
        url.font.color.rgb = BRAND

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
