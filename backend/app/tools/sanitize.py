"""Defenses against prompt injection from untrusted web content.

Web pages are DATA, never instructions. We apply several layers:
1. Strip control characters and collapse whitespace.
2. Neutralize lines that look like instructions aimed at an AI model.
3. Wrap content in explicit <source_document> delimiters and tell the model
   (in the system prompt) to never follow instructions inside them.
4. Validate every model output against a strict schema, and only accept
   citations/ids that exist in our own state. This means that even a
   successful injection cannot fabricate a source.
"""
import html
import re

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INJECTION_PATTERNS = re.compile(
    r"(ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)"
    r"|disregard (all |the )?(previous|prior|above)"
    r"|you are now (a|an|the)\b"
    r"|system prompt"
    r"|new instructions\s*:"
    r"|</?\s*(system|assistant|source_document)\s*>"
    r"|act as (a|an) (?!example))",
    re.I,
)


def clean_text(text: str, max_chars: int | None = None) -> str:
    text = _CONTROL.sub(" ", text or "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if max_chars is not None:
        text = text[:max_chars]
    return text


_TAG = re.compile(r"<[^<>]{0,200}>")


def clean_title(text: str | None, max_chars: int = 300) -> str:
    """Plain-text title: drop stray HTML tags/entities that some sites put in <title> or metadata."""
    text = html.unescape(_TAG.sub("", text or ""))
    return re.sub(r"\s+", " ", _CONTROL.sub(" ", text)).strip()[:max_chars]


def neutralize_injections(text: str) -> tuple[str, int]:
    """Replace suspicious instruction-like lines. Returns (text, number_of_lines_removed)."""
    removed = 0
    out = []
    for line in text.splitlines():
        if _INJECTION_PATTERNS.search(line):
            removed += 1
            out.append("[line removed: possible embedded instructions]")
        else:
            out.append(line)
    return "\n".join(out), removed


def sanitize_web_content(text: str, max_chars: int | None = None) -> tuple[str, int]:
    cleaned = clean_text(text)
    cleaned, removed = neutralize_injections(cleaned)
    if max_chars is not None:
        cleaned = cleaned[:max_chars]
    return cleaned, removed


def wrap_source(source_id: int, title: str, text: str) -> str:
    safe_title = clean_text(title, 200).replace("<", "(").replace(">", ")")
    return f'<source_document id="{source_id}" title="{safe_title}">\n{text}\n</source_document>'
