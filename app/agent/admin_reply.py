"""Answer an inquiry with the bot's model: app/services/admin_answers.py does the work and
is given the model call here, because a service never imports the agent."""
from app.agent import llm
from app.core.llm_types import Message
from app.services import admin_answers


def write(prompt, options):
    """One model call for one prompt, with the retries of llm._generate."""
    return llm._generate([Message("user", prompt)], options)


def answer_inquiry(ledger_id, admin_answer, save_to_knowledge=False):
    """admin_answers.answer_inquiry() with the model call filled in: for the route and
    the command line."""
    return admin_answers.answer_inquiry(ledger_id, admin_answer, save_to_knowledge, write=write)
