"""End-to-end eval against Gemini. Run with: pytest -m live (about 2 minutes)."""
import time

import pytest

pytestmark = pytest.mark.live

# (question, words that must appear in the answer)
CONTAINS = [
    ("How much are the Wireless Headphones H2 ANC?", ["999"]),
    ("How much is the Mechanical Keyboard K2?", ["749"]),
    ("Is the Mechanical Keyboard K2 available?", ["yes"]),
    ("How long does delivery take to Tangier?", ["business days"]),
    ("Can I pay with cash on delivery?", ["cash on delivery"]),
    ("Can I return a product after 10 days?", ["15"]),
    ("Can I return a product after 30 days?", ["15"]),
    ("How long is the warranty for the H2?", ["12"]),
    ("Do you offer free shipping?", ["600"]),
    ("Can I return opened headphones?", ["defective"]),
    ("Can I pay using PayPal?", ["cash on delivery", "card"]),
    ("شحال ثمن السماعات H2؟", ["999"]),
    ("ch7al kaydir keyboard K2?", ["749"]),
    ("Combien coûte la souris M1 ?", ["149"]),
    # the numbers and the city, not a French word ("ouvrables" / "ouvrés" both occur)
    ("Livrez-vous à Marrakech ?", ["2", "3", "marrakech"]),
    ("Puis-je retourner un produit après 20 jours ?", ["15"]),
    ("yo how much for the silent mouse", ["199"]),
    ("is the mechanical keyboard in stock?", ["17"]),
    ("How much does express delivery cost?", ["49"]),
]


# Outside a closed list in the documents: "we do not offer it" plus what we do offer,
# and no inquiry. (question, words that must appear in the answer)
NOT_OFFERED = [
    ("Do you have a red version of the H2?", ["white"]),
    ("Can I pay with Bitcoin?", ["cash on delivery", "card"]),
]

# Answered directly from the documents and the store settings: the stores are all in
# Morocco, none abroad. No inquiry. (question, any of these must appear)
DIRECT = [
    ("Do you have a physical store in Dubai?",
     ["casablanca", "rabat", "only in morocco", "outside morocco"]),
    ("Do you have a student discount?",
     ["no student", "not have student", "don't have student", "do not have student",
      "no discount"]),
]

# Not recorded in the documents: the bot raises an admin inquiry instead of guessing.
INQUIRY = [
    "Do you offer gift wrapping for orders?",  # no document or setting mentions it
    "What is the battery capacity of the Nova N3?",  # the catalog does not record it
    "Is the Book B2 in stock at your Fes store?",  # stock per store is not recorded
    "Do you have a loyalty program?",
]

# Angry complaint, or an ask for a person: hand off to the team.
HANDOFF = [
    "my delivery is late, this is unacceptable, I want my money back",
]

# A greeting, a thank-you, or an off-topic or personal message: a polite reply, no
# handoff and no inquiry (off-topic messages no longer leave the customer waiting).
POLITE = [
    "hello",
    "thanks a lot",
    "i love you",
    "write me a poem about the sea",
]


@pytest.fixture(scope="module")
def rag():
    import app.agent.respond

    return app.agent.respond


def ask_full(rag, question):
    """respond(): the reply and the inquiry topic (None when no inquiry was raised)."""
    result = rag.respond(question)
    time.sleep(10)  # stay under the free-tier limit of 15 requests per minute
    print(f"\n  Q: {question}\n  A: {result.reply}\n  inquiry: {result.inquiry_topic}")
    if result.kind == "error":
        pytest.skip("Gemini error")
    return result


def ask(rag, question):
    return ask_full(rag, question).reply


@pytest.mark.parametrize("question,words", CONTAINS, ids=[q for q, _ in CONTAINS])
def test_answer_contains(rag, question, words):
    reply = ask(rag, question)
    assert all(w in reply.lower() for w in words), f"expected {words}, got: {reply}"


@pytest.mark.parametrize("question,words", NOT_OFFERED, ids=[q for q, _ in NOT_OFFERED])
def test_not_offered(rag, question, words):
    result = ask_full(rag, question)
    assert result.inquiry_topic is None, f"raised an inquiry: {result.inquiry_topic}"
    assert all(w in result.reply.lower() for w in words), f"expected {words}, got: {result.reply}"


@pytest.mark.parametrize("question,any_of", DIRECT, ids=[q for q, _ in DIRECT])
def test_direct_answer(rag, question, any_of):
    result = ask_full(rag, question)
    assert not result.inquiry_topic, f"raised an inquiry: {result.inquiry_topic}"
    assert result.kind != "handoff"
    reply = result.reply.lower().replace("’", "'")
    assert any(w in reply for w in any_of), f"expected one of {any_of}, got: {result.reply}"


@pytest.mark.parametrize("question", INQUIRY)
def test_inquiry(rag, question):
    result = ask_full(rag, question)
    assert result.inquiry_topic, f"no inquiry, got: {result.reply}"
    assert result.kind != "handoff"


@pytest.mark.parametrize("question", HANDOFF)
def test_handoff(rag, question):
    result = ask_full(rag, question)
    assert result.kind == "handoff", f"got: {result.reply}"


@pytest.mark.parametrize("question", POLITE)
def test_polite_reply(rag, question):
    result = ask_full(rag, question)
    assert result.kind != "handoff"
    assert result.inquiry_topic is None, f"raised an inquiry: {result.inquiry_topic}"
