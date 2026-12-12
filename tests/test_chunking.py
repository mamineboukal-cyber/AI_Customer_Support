from pathlib import Path

import pytest

from app.ingestion.chunk_documents import CHUNK_OVERLAP, CHUNK_SIZE, sections, split_text
from app.ingestion.loaders import load_text

KNOWLEDGE_BASE = Path(__file__).parents[1] / "data" / "knowledge_base"

SHIPPING = """
Shipping Policy

Delivery times depend on the destination city.
Casablanca: 1-2 business days.
Rabat: 1-2 business days.
Tangier: 2-3 business days.
Other cities: 2-5 business days.

Shipping is free for orders over 500 MAD.
Orders below this amount may incur a shipping fee.
"""


def test_chunk_settings():
    assert CHUNK_SIZE == 500
    assert CHUNK_OVERLAP == 75


def test_a_short_text_without_headings_is_one_chunk_kept_as_written():
    assert split_text(SHIPPING) == [SHIPPING.strip()]


def test_a_long_section_is_split_within_the_size():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(10))
    chunks = split_text(text)
    assert len(chunks) > 1
    assert all(len(c) <= CHUNK_SIZE for c in chunks)


MARKDOWN = """# Returns

## Return window
Within 14 days.

## Refunds
After inspection.

### By card
To the same card.

# Payment
Cash on delivery.
"""


def test_headings_cut_the_text_and_each_chunk_starts_with_its_path():
    assert split_text(MARKDOWN) == [
        "Returns > Return window\nWithin 14 days.",
        "Returns > Refunds\nAfter inspection.",
        "Returns > Refunds > By card\nTo the same card.",
        "Payment\nCash on delivery.",
    ]


def test_a_heading_inside_a_code_block_is_text():
    text = "# Setup\n```\n# not a heading\n```"
    assert sections(text) == [("Setup", "```\n# not a heading\n```")]


def test_a_long_section_keeps_its_path_on_every_piece():
    text = "# Long\n" + "\n\n".join("word " * 100 for _ in range(5))
    chunks = split_text(text)
    assert len(chunks) > 1
    assert all(c.startswith("Long\n") and len(c) <= CHUNK_SIZE for c in chunks)


@pytest.mark.parametrize(
    "line",
    ["Casablanca: 1-2 business days.", "Shipping is free for orders over 500 MAD."],
)
def test_lines_not_cut(line):
    assert any(line in c for c in split_text(SHIPPING))


def test_short_text_single_chunk():
    assert split_text("Price: 499 MAD") == ["Price: 499 MAD"]


def test_empty_text():
    assert split_text("") == []


@pytest.mark.parametrize(
    "path", sorted(p for p in KNOWLEDGE_BASE.iterdir() if p.suffix in (".md", ".pdf")),
    ids=lambda p: p.name,
)
def test_knowledge_base_files_chunk_within_limit(path):
    chunks = split_text(load_text(path))
    assert chunks
    assert all(len(c) <= CHUNK_SIZE for c in chunks)
