"""Adaptive assessments and the adaptation they trigger."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..engine.adaptation import on_assessment_completed
from ..engine.assessment_engine import (
    AssessmentError,
    assessment_result,
    has_questions,
    start_assessment,
    submit_answer,
)
from ..engine.explain import explain_assessment
from ..engine.skill_graph import get_skill_graph
from ..models import Assessment, Learner, User
from ..schemas import (
    AssessmentAnswerRequest,
    AssessmentAnswerResponse,
    AssessmentStartRequest,
    AssessmentStartResponse,
    AssessmentSummaryOut,
)
from .deps import current_user, get_learner, iso, serialize_revision

logger = logging.getLogger(__name__)
router = APIRouter(tags=["assessments"])


@router.post("/api/learners/{learner_id}/assessments", response_model=AssessmentStartResponse)
def start(
    payload: AssessmentStartRequest,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    graph = get_skill_graph(db)
    if payload.skill_id not in graph:
        raise HTTPException(status_code=404, detail="Unknown skill")
    if not has_questions(db, payload.skill_id):
        raise HTTPException(
            status_code=409,
            detail=f"No assessment items are available for {graph.name(payload.skill_id)} yet",
        )
    try:
        assessment, question = start_assessment(db, learner, payload.skill_id)
    except AssessmentError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    return AssessmentStartResponse(
        assessment_id=assessment.id,
        skill_id=assessment.skill_id,
        skill_name=graph.name(assessment.skill_id),
        question=question,
    )


@router.get("/api/learners/{learner_id}/assessments", response_model=list[AssessmentSummaryOut])
def list_assessments(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    graph = get_skill_graph(db)
    rows = (
        db.query(Assessment)
        .filter(Assessment.learner_id == learner.id)
        .order_by(Assessment.created_at.desc())
        .limit(25)
        .all()
    )
    return [
        AssessmentSummaryOut(
            id=row.id,
            skill_id=row.skill_id,
            skill_name=graph.name(row.skill_id),
            status=row.status,
            score=row.score,
            estimated_proficiency=row.estimated_proficiency,
            weak_topics=list(row.weak_topics or []),
            strong_topics=list(row.strong_topics or []),
            completed_at=iso(row.completed_at),
        )
        for row in rows
    ]


@router.post("/api/assessments/{assessment_id}/answer", response_model=AssessmentAnswerResponse)
def answer(
    assessment_id: str,
    payload: AssessmentAnswerRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Unknown assessment")
    learner = db.get(Learner, assessment.learner_id)
    # 404 rather than 403 so assessment ids cannot be probed across accounts.
    if learner is None or learner.user_id != user.id:
        raise HTTPException(status_code=404, detail="Unknown assessment")

    try:
        outcome = submit_answer(db, assessment, payload.question_id, payload.selected_index)
    except AssessmentError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    adaptation = None
    if outcome["completed"]:
        graph = get_skill_graph(db)
        result = outcome["result"]
        skill_name = graph.name(assessment.skill_id)
        applied = on_assessment_completed(db, learner, assessment, result)
        adaptation = {
            "headline": applied["headline"],
            "path_version": applied["path"].version,
            "revision": serialize_revision(applied["revision"]),
            "summary": applied["path"].summary or {},
            "explanation": explain_assessment(result, skill_name),
        }
    db.commit()

    return AssessmentAnswerResponse(
        feedback=outcome["feedback"],
        next_question=outcome["next_question"],
        completed=outcome["completed"],
        result=outcome["result"],
        adaptation=adaptation,
    )


@router.get("/api/assessments/{assessment_id}")
def get_assessment(
    assessment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Unknown assessment")
    owner = db.get(Learner, assessment.learner_id)
    if owner is None or owner.user_id != user.id:
        raise HTTPException(status_code=404, detail="Unknown assessment")
    graph = get_skill_graph(db)
    payload = assessment_result(db, assessment) if assessment.status == "completed" else None
    return {
        "id": assessment.id,
        "skill_id": assessment.skill_id,
        "skill_name": graph.name(assessment.skill_id),
        "status": assessment.status,
        "result": payload,
        "explanation": explain_assessment(payload, graph.name(assessment.skill_id))
        if payload
        else [],
    }
