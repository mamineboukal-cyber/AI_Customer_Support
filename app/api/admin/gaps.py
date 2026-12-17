"""Knowledge gaps: what the bot could not answer, grouped by topic."""
from fastapi import APIRouter, Query

from app.api.admin.common import DetailErrorRoute, _error
from app.services import knowledge_gaps

router = APIRouter(route_class=DetailErrorRoute)


@router.get("/knowledge-gaps")
def list_knowledge_gaps(days: int = Query(knowledge_gaps.DEFAULT_DAYS, ge=1, le=365)):
    """Customer questions of the last `days` days that raised an inquiry still missing
    from the knowledge base, were handed off, or got a thumbs down, grouped by topic,
    most frequent first (app/knowledge_gaps.py)."""
    try:
        return knowledge_gaps.knowledge_gaps(days)
    except Exception as e:
        return _error(500, f"could not read the knowledge gaps: {type(e).__name__}: {e}")
