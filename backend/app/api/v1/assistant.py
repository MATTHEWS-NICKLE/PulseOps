from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.simulation import AssistantQueryRequest, AssistantQueryResponse
from app.services.assistant_service import query_incident_assistant

router = APIRouter(prefix="/assistant", tags=["AI Investigation Assistant"])


@router.post("/query", response_model=AssistantQueryResponse)
def query_assistant(
    payload: AssistantQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return query_incident_assistant(
        db,
        question=payload.question,
        incident_id=payload.incident_id,
    )
