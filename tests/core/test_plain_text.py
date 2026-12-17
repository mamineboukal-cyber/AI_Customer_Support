"""plain_text(): the chat page and the dashboard show replies as plain text, so markdown
the model still writes is turned into plain text. No database, no model."""
import pytest

from app.core.plain_text import plain_text


@pytest.mark.parametrize("raw, clean", [
    ("**Wireless Headphones X1** costs 499 MAD.", "Wireless Headphones X1 costs 499 MAD."),
    ("__bold__ and *italic* and _also_", "bold and italic and also"),
    ("1. **سماعات الرأس** - 499 درهم", "1. سماعات الرأس - 499 درهم"),
    ("## Delivery\nWe deliver across Morocco.", "Delivery\nWe deliver across Morocco."),
    ("Use code `WELCOME`.", "Use code WELCOME."),
    ("See [our returns page](https://example.com/returns).",
     "See our returns page (https://example.com/returns)."),
    ("* Black\n* White", "- Black\n- White"),
    ("- Black\n- White", "- Black\n- White"),
])
def test_markdown_becomes_plain_text(raw, clean):
    assert plain_text(raw) == clean


@pytest.mark.parametrize("text", [
    "2 * 3 = 6",
    "Price: 499 MAD (about 45 EUR).",
    "snake_case_names stay as they are",
    "Delivery takes 1-2 days * conditions apply",
    "واش كاين K1؟",
    "Line one\n\nLine two",
])
def test_plain_text_is_left_alone(text):
    assert plain_text(text) == text


def test_numbers_are_never_removed():
    raw = "**K1**: 699 MAD, **12**-month warranty, 8 in stock"
    assert [c for c in plain_text(raw) if c.isdigit()] == [c for c in raw if c.isdigit()]
