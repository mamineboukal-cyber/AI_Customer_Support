"""plain_text(): markdown the model writes, turned into plain text.

The chat page and the dashboard show replies as plain text (never as HTML or markdown),
so "**X1**" would reach the customer with its stars. The rules ask the model for plain
text; this catches what still slips through. Only clear markdown is changed: bold and
italic markers around a word, headings, inline code, links, and "* " bullets. Digits
are never removed (the bot's and the admin answers' number checks rely on them), and a
lone "*" (for example "2 * 3") is left alone.
"""
import re

# **bold** and __bold__
_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
# *italic* and _italic_, only when the markers hug a word and stand apart from letters
# (so "2 * 3" and snake_case stay as they are)
_ITALIC = re.compile(r"(?<![\w*])([*_])(?=[^\s*_])(.+?)(?<=[^\s*_])\1(?![\w*])")
_HEADING = re.compile(r"^#{1,6}[ \t]+", re.MULTILINE)
_CODE = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[([^\]\n]+)\]\((\S+?)\)")
_STAR_BULLET = re.compile(r"^([ \t]*)\*[ \t]+", re.MULTILINE)


def plain_text(text: str) -> str:
    text = _LINK.sub(r"\1 (\2)", text)
    text = _CODE.sub(r"\1", text)
    text = _HEADING.sub("", text)
    text = _STAR_BULLET.sub(r"\1- ", text)
    text = _BOLD.sub(r"\2", text)
    text = _ITALIC.sub(r"\2", text)
    return text
