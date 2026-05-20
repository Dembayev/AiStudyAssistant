"""Convert LLM markdown-ish output to Telegram-safe HTML.

Why HTML and not MarkdownV2:
- MarkdownV2 requires escaping a dozen characters; LLMs slip on this constantly.
- HTML is a small whitelist of tags that Telegram supports.
- Pre-escaping content with html.escape then injecting whitelisted tags is robust.
"""
from __future__ import annotations

import html
import re
from typing import Iterable

TELEGRAM_MAX_LEN = 4096  # hard limit per message


# ---------------------------------------------------------------------- #
# Public API
# ---------------------------------------------------------------------- #


def to_telegram_html(text: str) -> list[str]:
    """Convert LLM output (markdown-ish) into Telegram HTML messages.

    Returns a list because the message may need to be split across multiple
    Telegram messages (4096-char limit).
    """
    rendered = _render(text)
    return _split_for_telegram(rendered, TELEGRAM_MAX_LEN)


# ---------------------------------------------------------------------- #
# Renderer
# ---------------------------------------------------------------------- #

# Order matters: we tokenize fenced code first (escaping its content),
# then process the rest of the document.

_FENCE_RE = re.compile(r"```(\w+)?\n(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def _render(text: str) -> str:
    placeholders: dict[str, str] = {}

    def stash_fence(match: re.Match[str]) -> str:
        lang = match.group(1) or ""
        code = match.group(2)
        escaped = html.escape(code)
        if lang:
            block = (
                f'<pre><code class="language-{html.escape(lang)}">{escaped}</code></pre>'
            )
        else:
            block = f"<pre>{escaped}</pre>"
        key = f"\x00FENCE{len(placeholders)}\x00"
        placeholders[key] = block
        return key

    def stash_inline_code(match: re.Match[str]) -> str:
        code = match.group(1)
        escaped = html.escape(code)
        block = f"<code>{escaped}</code>"
        key = f"\x00CODE{len(placeholders)}\x00"
        placeholders[key] = block
        return key

    # 1. Extract code blocks before anything else (their content must NOT be re-processed)
    text = _FENCE_RE.sub(stash_fence, text)
    text = _INLINE_CODE_RE.sub(stash_inline_code, text)

    # 2. Now escape the remaining HTML special chars in prose
    text = html.escape(text)

    # 3. Apply structural markup
    text = _HEADING_RE.sub(lambda m: f"<b>{m.group(2).strip()}</b>", text)
    text = _BOLD_RE.sub(lambda m: f"<b>{m.group(1)}</b>", text)
    text = _ITALIC_RE.sub(lambda m: f"<i>{m.group(1)}</i>", text)

    # 4. Restore code placeholders
    for key, block in placeholders.items():
        text = text.replace(key, block)

    # 5. Trim excess blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------- #
# Splitting
# ---------------------------------------------------------------------- #


def _split_for_telegram(text: str, limit: int) -> list[str]:
    """Split text safely, preferring boundaries between paragraphs / lines."""
    if len(text) <= limit:
        return [text]

    parts: list[str] = []
    remaining = text
    while len(remaining) > limit:
        cut = _safe_cut_index(remaining, limit)
        parts.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    if remaining:
        parts.append(remaining)
    return parts


def _safe_cut_index(text: str, limit: int) -> int:
    """Find a cut point ≤ limit, preferring paragraph > line > word boundary."""
    window = text[:limit]
    for sep in ("\n\n", "\n", ". ", " "):
        idx = window.rfind(sep)
        if idx >= int(limit * 0.5):  # don't cut too short
            return idx + len(sep)
    return limit


# ---------------------------------------------------------------------- #
# Tiny helpers
# ---------------------------------------------------------------------- #


def join_lines(*lines: str) -> str:
    """Tiny helper for hand-built static messages."""
    return "\n".join(line for line in lines if line is not None)


def humanize_intent(intent: str) -> str:
    return {
        "math": "математика",
        "code": "программирование",
        "english": "английский",
        "concept": "теория",
        "check": "проверка ответа",
        "exam": "экзамен",
        "meta": "о боте",
        "unclear": "не уверен",
    }.get(intent, intent)
