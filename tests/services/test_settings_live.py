"""A store fact edited by the admin reaches a real Gemini answer, on the throwaway test DB.
Run with: pytest -m live -s -k test_edited_support_hours_reach_the_answer"""
import pytest

from tests.services.test_settings import reset

pytestmark = pytest.mark.live

# Nothing like this is in the knowledge base (which has no support hours at all).
NEW_HOURS = "Every day from 07:15 to 23:45, Sunday included"


def test_edited_support_hours_reach_the_answer(memory_db):
    from app.agent.respond import respond

    reset(memory_db)
    memory_db.execute("UPDATE settings SET value = %s WHERE key = 'support_hours'", (NEW_HOURS,))
    try:
        result = respond("What are your support hours?")
    finally:
        reset(memory_db)
    print(f"\n  support_hours: {NEW_HOURS}\n  reply: {result.reply}")

    reply = result.reply.lower()
    assert result.inquiry_topic is None
    assert "7:15" in reply, result.reply
    assert "23:45" in reply or "11:45" in reply, result.reply
