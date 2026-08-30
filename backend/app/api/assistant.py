"""The conversational learning assistant.

The assistant answers from the learner's real state and can request exactly one
plan change per message. The requested change is validated here and executed
through the normal adaptation pipeline, so anything the assistant does is
identical to what the UI buttons do - including producing a visible revision.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..ai.assistant import build_context, respond
from ..database import get_db
from ..engine.adaptation import current_state, on_feedback
from ..engine.assessment_engine import has_questions
from ..engine.learner_model import proficiency_map
from ..models import ChatMessage, Learner
from ..schemas import AssistantRequest, AssistantResponse, ChatMessageOut
from .deps import get_learner, iso, serialize_revision

logger = logging.getLogger(__name__)
router = APIRouter(tags=["assistant"])

SUGGESTIONS = [
    "Why am I learning this?",
    "I already know CNNs.",
    "I only have 4 hours this week.",
    "What should I do next?",
]

# Feedback kinds the assistant is allowed to trigger.
MUTATING_ACTIONS = {"mark_known", "too_easy", "too_hard", "change_availability"}
FEEDBACK_KIND = {
    "mark_known": "already_known",
    "too_easy": "too_easy",
    "too_hard": "too_hard",
    "change_availability": "availability_change",
}


@router.get("/api/learners/{learner_id}/chat", response_model=list[ChatMessageOut])
def history(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.learner_id == learner.id)
        .order_by(ChatMessage.created_at.asc())
        .limit(100)
        .all()
    )
    return [
        ChatMessageOut(
            role=row.role,
            content=row.content,
            actions=list(row.actions or []),
            created_at=iso(row.created_at) or "",
        )
        for row in rows
    ]


@router.post("/api/learners/{learner_id}/chat", response_model=AssistantResponse)
def chat(
    payload: AssistantRequest,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    state = current_state(db, learner)
    graph = state["graph"]
    report = state["report"]
    phases = state["phases"]

    prior = (
        db.query(ChatMessage)
        .filter(ChatMessage.learner_id == learner.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(6)
        .all()
    )
    prior_turns = [{"role": m.role, "content": m.content} for m in reversed(prior)]

    context = build_context(
        learner=learner,
        goal_title=state["goal_title"],
        report=report,
        phases=phases,
        summary=state["summary"],
        next_action=state["next_action"],
    )
    proficiency = proficiency_map(db, learner.id, graph)

    reply, kind, skill_id, value, info = respond(
        message=payload.message,
        history=prior_turns,
        context=context,
        graph=graph,
        report=report,
        phases=phases,
        goal_title=state["goal_title"],
        proficiency=proficiency,
    )

    db.add(ChatMessage(learner_id=learner.id, role="user", content=payload.message, actions=[]))

    action_record: dict | None = None
    revision = None

    if kind in MUTATING_ACTIONS:
        try:
            outcome = on_feedback(
                db,
                learner,
                FEEDBACK_KIND[kind],
                skill_id=skill_id,
                value=value if kind == "change_availability" else (value or None),
                note="Requested through the assistant",
            )
            revision = serialize_revision(outcome["revision"])
            action_record = {
                "kind": kind,
                "skill_id": skill_id,
                "skill_name": graph.name(skill_id) if skill_id else None,
                "value": value,
                "headline": outcome["headline"],
                "path_version": outcome["path"].version,
            }
            if revision is None:
                # The model was applied but the roadmap did not need to change.
                action_record["headline"] = outcome["headline"] + " (roadmap unchanged)"
        except ValueError as exc:
            logger.info("Assistant action rejected: %s", exc)
            action_record = None
    elif kind == "start_assessment" and skill_id:
        if has_questions(db, skill_id):
            action_record = {
                "kind": "start_assessment",
                "skill_id": skill_id,
                "skill_name": graph.name(skill_id),
                "value": 0,
                "headline": f"Ready to assess {graph.name(skill_id)}.",
                "path_version": None,
            }

    db.add(
        ChatMessage(
            learner_id=learner.id,
            role="assistant",
            content=reply,
            actions=[action_record] if action_record else [],
        )
    )
    db.commit()

    return AssistantResponse(
        reply=reply,
        action=action_record,
        adapted=revision is not None,
        revision=revision,
        ai_source="llm" if info.used_llm else "deterministic",
        suggestions=SUGGESTIONS,
    )


@router.delete("/api/learners/{learner_id}/chat")
def clear_history(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    deleted = (
        db.query(ChatMessage).filter(ChatMessage.learner_id == learner.id).delete()
    )
    db.commit()
    if deleted is None:
        raise HTTPException(status_code=500, detail="Could not clear history")
    return {"deleted": deleted}
