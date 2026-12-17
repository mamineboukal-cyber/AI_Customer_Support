"""Hide a customer's personal details before their text leaves the server.

mask_pii() replaces email addresses, phone numbers and card numbers with [email],
[phone] and [card]. chat_turn() applies it to the customer's message and to the
conversation history it sends to Gemini, so the model provider and the LangSmith
traces never see them. The database keeps the messages as written: the store's team
may need the email or phone a customer gave to reach them.

- email: anything@domain.tld
- card: 13 to 19 digits, possibly in groups split by spaces or dashes, that pass the
  Luhn check every card number passes (an order number or a price almost never does)
- phone: a Moroccan number (+212 / 00212 / 0, then 5, 6 or 7, then 8 digits, spaces,
  dots or dashes allowed), or any number written with a leading + and 8 to 15 digits
"""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
CARD = re.compile(r"(?<![\d+])\d(?:[ -]?\d){12,18}(?!\d)")
PHONE = re.compile(
    r"(?<![\w+])(?:(?:\+|00)212[ .-]?|0)[5-7](?:[ .-]?\d){8}(?!\d)"
    r"|(?<![\w+])\+\d(?:[ .-]?\d){7,14}(?!\d)"
)


def luhn_ok(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _card(match):
    digits = re.sub(r"\D", "", match.group())
    return "[card]" if luhn_ok(digits) else match.group()


def mask_pii(text):
    """The text with emails, card numbers and phone numbers replaced (see above)."""
    if not text:
        return text
    text = EMAIL.sub("[email]", text)
    # phones first: a 14-digit 00212... number could pass the card check by chance
    text = PHONE.sub("[phone]", text)
    return CARD.sub(_card, text)
