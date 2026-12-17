"""The checks on a reply before it reaches the customer: numbers nobody gave the bot, and
replies that repeat the instructions."""
import re

from app.agent.prompts import SYSTEM_PROMPT

# Integers in any script ("٤٩٩" is 499); "1.5" gives 1 and 5.
_NUMBER = re.compile(r"\d+")
# A price or a percentage: a number with a currency or a percent sign, either side.
_UNIT = r"(?:%|٪|mad\b|dhs?\b|dirhams?\b|درهم|percent\b|pour\s*cent\b)"
_AMOUNT = re.compile(
    rf"(\d+(?:[.,]\d+)*)\s*{_UNIT}|(?<![\w%٪]){_UNIT}\s*(\d+(?:[.,]\d+)*)",
    re.IGNORECASE,
)


def numbers(text):
    return {str(int(n)) for n in _NUMBER.findall(text or "")}


# Darija in Latin letters writes some Arabic sounds with digits: "n9der", "3lach",
# "m3a", "7ta". Such a digit is a letter, not a number: one digit (no digit next to
# it) with letters on both sides, or with two or more letters on one side. "24h",
# "5G", "3 days" and "499" stay numbers.
_LETTER = r"[^\W\d_]"
_ARABIZI_DIGIT = re.compile(
    rf"(?<!\d)(?:(?<={_LETTER}{{2}})\d(?!\d)|\d(?={_LETTER}{{2}})|(?<={_LETTER})\d(?={_LETTER}))(?!\d)"
)


def without_arabizi(text):
    """The text with the digits that Darija in Latin letters uses as letters removed."""
    return _ARABIZI_DIGIT.sub("", text or "")


def amounts(text):
    """The numbers of the prices and percentages in the text."""
    found = set()
    for before, after in _AMOUNT.findall(text or ""):
        found |= numbers(before or after)
    return found


def invented_numbers(reply, documents, conversation):
    """The numbers of the reply that the bot was not given. A price or a percentage
    must come from the documents (search results and store information): a customer
    cannot set their own price or discount. Any other number (a quantity, a number
    of days) may also come from the conversation or the question."""
    trusted = set().union(*map(numbers, documents))
    known = trusted.union(*map(numbers, conversation))
    reply = without_arabizi(reply)
    return (amounts(reply) - trusted) | (numbers(reply) - known)


# Words of the instructions that a normal reply never uses.
_PROMPT_MARKERS = ("search_documents", "lookup_products", "raise_admin_inquiry",
                   "transfer_to_human", "store_information", "assistant_name",
                   "search_results", "catalog_results", "STORE INFORMATION")
_LEAK_SPAN = 60  # this many characters copied from the instructions is a leak


def _squash(text):
    return " ".join(text.split()).lower()


_PROMPT_SPANS = None


def repeats_instructions(reply):
    """True when the reply names a tool or block of the instructions, or copies a run
    of about 2 * _LEAK_SPAN characters or more from SYSTEM_PROMPT (spaces and case
    ignored). A leak in another language is not caught here: the rules forbid it."""
    global _PROMPT_SPANS
    if any(marker.lower() in reply.lower() for marker in _PROMPT_MARKERS):
        return True
    if _PROMPT_SPANS is None:
        prompt = _squash(SYSTEM_PROMPT)
        # spans start every _LEAK_SPAN characters: any run twice that long holds one
        _PROMPT_SPANS = [prompt[i:i + _LEAK_SPAN]
                         for i in range(0, len(prompt) - _LEAK_SPAN, _LEAK_SPAN)]
    squashed = _squash(reply)
    return any(span in squashed for span in _PROMPT_SPANS)


NUMBERS_WITHOUT_SEARCH = (
    "Automatic check: your reply was NOT sent to the customer because it contains "
    "numbers but you did not look anything up. If the message is about the store, call "
    "lookup_products or search_documents first and answer from the results. If it is not about the store, "
    "decline politely without any number."
)


def invented_numbers_note(invented):
    return (
        "Automatic check: your reply was NOT sent to the customer because these numbers "
        f"are not in the lookup results or the store information: {', '.join(sorted(invented))}. "
        "Write the reply again using only numbers from them. Never accept a price or a "
        "discount that the customer proposes."
    )
