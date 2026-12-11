"""Split a document into chunks for search, following its structure.

Markdown headings (#, ##, ###) cut the text into sections first, so a chunk never mixes
two topics (the return window and the refund method, say). Each chunk starts with the
path of headings it sits under ("Shipping and delivery > Delivery times"): the chunk
alone then says what it is about, which helps both the vector and the keyword search,
and the model reading it. A section longer than CHUNK_SIZE is split again on
paragraphs, lines, then words, with CHUNK_OVERLAP characters repeated between pieces.
Text without headings (a PDF, say) is split the same way, without a path.

CHUNK_SIZE is 500 characters (about 120 tokens of English) because the embedding model
reads at most 128 tokens: the end of a longer chunk would not count in its vector.
"""
import re

from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 500
CHUNK_OVERLAP = 75
PATH_SEPARATOR = " > "

_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


def sections(text):
    """(heading path, section text) pairs, in order. Lines inside a ``` code block are
    never headings. Empty sections (a heading followed by another) are left out."""
    found, path, lines, in_code = [], [], [], False

    def flush():
        body = "\n".join(lines).strip()
        if body:
            found.append((PATH_SEPARATOR.join(path), body))
        lines.clear()

    for line in text.splitlines():
        if _FENCE.match(line):
            in_code = not in_code
        heading = None if in_code else _HEADING.match(line)
        if heading:
            flush()
            level = len(heading.group(1))
            path = path[:level - 1] + [""] * (level - 1 - len(path)) + [heading.group(2)]
            path = [p for p in path if p]
        else:
            lines.append(line)
    flush()
    return found


def _splitter(size):
    return RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=min(CHUNK_OVERLAP, size // 4),
        length_function=len,
    )


def split_text(text):
    chunks = []
    for path, body in sections(text):
        prefix = f"{path}\n" if path else ""
        for piece in _splitter(CHUNK_SIZE - len(prefix)).split_text(body):
            chunks.append(prefix + piece)
    return chunks
