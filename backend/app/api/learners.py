"""Learner profile, gaps, roadmap, recommendations, activities and feedback."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engine.adaptation import (
    current_state,
    goal_title_for,
    on_feedback,
    on_resource_progress,
    remediation_skills,
    requirements_for_learner,
)
from ..engine.explain import explain_skill, explain_skip
from ..engine.gap_analysis import analyze_gaps, expand_with_prerequisites
from ..engine.learner_model import (
    proficiency_map,
    recently_improved,
    recompute_estimates,
    skill_rows,
)
from ..engine.recommender import COMPONENT_LABELS, WEIGHTS, score_resources
from ..engine.skill_graph import get_skill_graph
from ..models import Activity, Assessment, Learner, LearningPath, PathRevision, Resource, User
from ..schemas import (
    ActivityRequest,
    ActivityResponse,
    AdaptationResponse,
    DashboardResponse,
    FeedbackRequest,
    GapResponse,
    PathResponse,
    ProfileResponse,
    RecommendationResponse,
    RevisionOut,
)
from .deps import (
    current_user,
    get_learner,
    iso,
    latest_revision,
    serialize_learner,
    serialize_revision,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/learners", tags=["learners"])


@router.get("")
def list_learners(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    limit: int = Query(default=20, ge=1, le=100),
):
    """This account's profiles, newest first - used to resume a session."""
    rows = (
        db.query(Learner)
        .filter(Learner.user_id == user.id)
        .order_by(Learner.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": row.id,
            "name": row.name,
            "goal_title": goal_title_for(db, row),
            "created_at": iso(row.created_at),
            "is_demo": row.is_demo,
        }
        for row in rows
    ]


@router.get("/{learner_id}", response_model=ProfileResponse)
def get_profile(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    graph = get_skill_graph(db)
    recompute_estimates(db, learner.id, graph)
    db.commit()

    requirements = expand_with_prerequisites(requirements_for_learner(db, learner), graph)
    proficiency = proficiency_map(db, learner.id, graph)
    rows = skill_rows(db, learner.id)
    confidence = {sid: row.confidence for sid, row in rows.items()}
    report = analyze_gaps(requirements, proficiency, graph, confidence)
    gaps = report.by_id()

    skills = []
    # Everything required for the goal, plus anything the learner has evidence for.
    skill_ids = sorted(set(requirements) | set(rows))
    for skill_id in skill_ids:
        node = graph.get(skill_id)
        if node is None:
            continue
        row = rows.get(skill_id)
        gap = gaps.get(skill_id)
        skills.append(
            {
                "skill_id": skill_id,
                "name": node.name,
                "category": node.category,
                "description": node.description,
                "difficulty": node.difficulty,
                "self_reported": row.self_reported if row else None,
                "assessed": row.assessed if row else None,
                "estimated": row.estimated if row else 0.0,
                "confidence": row.confidence if row else 0.2,
                "evidence": list(row.evidence or []) if row else [],
                "target": gap.target if gap else None,
                "gap": gap.gap if gap else None,
                "status": gap.status if gap else None,
                "is_required": skill_id in requirements,
            }
        )
    skills.sort(key=lambda s: (-(s["target"] or 0) * (s["gap"] or 0), s["name"]))

    assessments_taken = db.scalar(
        select(func.count(Assessment.id)).where(
            Assessment.learner_id == learner.id, Assessment.status == "completed"
        )
    )
    resources_completed = db.scalar(
        select(func.count(Activity.id)).where(
            Activity.learner_id == learner.id, Activity.status == "completed"
        )
    )

    return ProfileResponse(
        learner=serialize_learner(db, learner),
        skills=skills,
        goal_title=goal_title_for(db, learner),
        goal_coverage=report.goal_coverage,
        assessments_taken=assessments_taken or 0,
        resources_completed=resources_completed or 0,
    )


@router.get("/{learner_id}/gaps", response_model=GapResponse)
def get_gaps(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    graph = get_skill_graph(db)
    recompute_estimates(db, learner.id, graph)
    db.commit()
    requirements = expand_with_prerequisites(requirements_for_learner(db, learner), graph)
    proficiency = proficiency_map(db, learner.id, graph)
    rows = skill_rows(db, learner.id)
    report = analyze_gaps(
        requirements, proficiency, graph, {sid: r.confidence for sid, r in rows.items()}
    )
    return GapResponse(
        goal_title=goal_title_for(db, learner),
        goal_coverage=report.goal_coverage,
        items=[i.to_dict() for i in report.items],
        priority_gaps=[i.to_dict() for i in report.priority_gaps],
        blocked=[i.to_dict() for i in report.blocked],
        buckets={
            "mastered": report.mastered,
            "on_track": report.on_track,
            "weak": report.weak,
            "missing": report.missing,
        },
    )


@router.get("/{learner_id}/path", response_model=PathResponse)
def get_path(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    state = current_state(db, learner)
    db.commit()
    path: LearningPath | None = state["path"]
    skipped = []
    if path is None:
        skipped = []
    else:
        # `skipped` is recomputed rather than stored: it is a view of the
        # current gap report, not a property of the saved roadmap.
        skipped = [
            {
                "skill_id": item.skill_id,
                "name": item.name,
                "current": item.current,
                "reason": explain_skip(item),
            }
            for item in state["report"].items
            if item.status == "mastered"
        ]
    return PathResponse(
        path_id=path.id if path else None,
        version=path.version if path else 0,
        goal_title=state["goal_title"],
        summary=state["summary"],
        phases=state["phases"],
        skipped=skipped,
        next_action=state["next_action"],
        latest_revision=serialize_revision(latest_revision(db, learner.id)),
    )


@router.get("/{learner_id}/path/revisions", response_model=list[RevisionOut])
def get_revisions(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    rows = (
        db.query(PathRevision)
        .filter(PathRevision.learner_id == learner.id)
        .order_by(PathRevision.created_at.desc())
        .limit(30)
        .all()
    )
    return [serialize_revision(r) for r in rows]


@router.get("/{learner_id}/dashboard", response_model=DashboardResponse)
def get_dashboard(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    state = current_state(db, learner)
    db.commit()
    report = state["report"]
    phases = state["phases"]
    graph = state["graph"]

    activities = db.query(Activity).filter(Activity.learner_id == learner.id).all()
    completed = [a for a in activities if a.status == "completed"]
    in_progress = [a for a in activities if a.status == "in_progress"]
    minutes = sum(a.minutes_spent for a in activities)

    if not minutes and completed:
        # Fall back to catalog durations when the learner did not log time.
        resources = {
            r.id: r
            for r in db.scalars(
                select(Resource).where(Resource.id.in_([a.resource_id for a in completed]))
            ).all()
        }
        minutes = sum(resources[a.resource_id].minutes for a in completed if a.resource_id in resources)

    assessments_taken = db.scalar(
        select(func.count(Assessment.id)).where(
            Assessment.learner_id == learner.id, Assessment.status == "completed"
        )
    )

    rows = skill_rows(db, learner.id)
    skills = [
        {
            "skill_id": item.skill_id,
            "name": item.name,
            "category": item.category,
            "current": item.current,
            "target": item.target,
            "gap": item.gap,
            "status": item.status,
            "confidence": item.confidence,
            "assessed": rows[item.skill_id].assessed if item.skill_id in rows else None,
            "self_reported": rows[item.skill_id].self_reported if item.skill_id in rows else None,
        }
        for item in report.items
    ]

    improved = []
    for entry in recently_improved(db, learner.id):
        node = graph.get(entry["skill_id"])
        if node:
            improved.append({**entry, "name": node.name})

    total_items = sum(p.get("total_items", 0) for p in phases)
    done_items = sum(p.get("completed_items", 0) for p in phases)

    return DashboardResponse(
        learner=serialize_learner(db, learner),
        goal_title=state["goal_title"],
        goal_coverage=report.goal_coverage,
        summary=state["summary"],
        current_phase=next((p for p in phases if p.get("status") == "current"), None),
        next_action=state["next_action"],
        phases=phases,
        skills=skills,
        recently_improved=improved,
        stats={
            "resources_completed": len(completed),
            "resources_in_progress": len(in_progress),
            "assessments_taken": assessments_taken or 0,
            "hours_invested": round(minutes / 60.0, 1),
            "skills_mastered": len(report.mastered),
            "skills_tracked": len(report.items),
            "items_total": total_items,
            "items_completed": done_items,
            "completion_pct": round(100.0 * done_items / total_items, 1) if total_items else 0.0,
            "path_version": state["path"].version if state["path"] else 0,
        },
        latest_revision=serialize_revision(latest_revision(db, learner.id)),
        priority_gaps=[i.to_dict() for i in report.priority_gaps],
    )


@router.get("/{learner_id}/recommendations", response_model=RecommendationResponse)
def get_recommendations(
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
    skill_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=6, ge=1, le=20),
):
    graph = get_skill_graph(db)
    recompute_estimates(db, learner.id, graph)
    db.commit()
    requirements = expand_with_prerequisites(requirements_for_learner(db, learner), graph)
    proficiency = proficiency_map(db, learner.id, graph)
    report = analyze_gaps(requirements, proficiency, graph)
    gaps = report.by_id()

    if skill_id:
        if skill_id not in graph:
            raise HTTPException(status_code=404, detail="Unknown skill")
        targets = [skill_id]
    else:
        targets = [item.skill_id for item in report.priority_gaps]

    items = score_resources(
        db,
        learner=learner,
        skill_ids=targets,
        gaps=gaps,
        graph=graph,
        proficiency=proficiency,
        limit=limit,
        remediation_skills=remediation_skills(db, learner),
    )
    return RecommendationResponse(
        skill_id=skill_id,
        items=[i.to_dict() for i in items],
        weights={COMPONENT_LABELS[k]: v for k, v in WEIGHTS.items()},
    )


@router.get("/{learner_id}/explain/{skill_id}")
def explain(
    skill_id: str,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    graph = get_skill_graph(db)
    if skill_id not in graph:
        raise HTTPException(status_code=404, detail="Unknown skill")
    requirements = expand_with_prerequisites(requirements_for_learner(db, learner), graph)
    proficiency = proficiency_map(db, learner.id, graph)
    report = analyze_gaps(requirements, proficiency, graph)
    gap = report.by_id().get(skill_id)
    if gap is None:
        node = graph.get(skill_id)
        return {
            "headline": f"About {node.name}",
            "bullets": [
                node.description,
                "This skill is not required for your current goal.",
            ],
            "source": "deterministic",
        }
    return explain_skill(gap, graph, goal_title_for(db, learner), proficiency)


@router.post("/{learner_id}/activities", response_model=ActivityResponse)
def update_activity(
    payload: ActivityRequest,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    resource = db.get(Resource, payload.resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Unknown resource")

    activity = db.scalar(
        select(Activity).where(
            Activity.learner_id == learner.id, Activity.resource_id == payload.resource_id
        )
    )
    previous_status = activity.status if activity else "not_started"
    if activity is None:
        activity = Activity(learner_id=learner.id, resource_id=payload.resource_id)
        db.add(activity)

    activity.status = payload.status
    if payload.minutes_spent is not None:
        activity.minutes_spent = payload.minutes_spent
    elif payload.status == "completed" and not activity.minutes_spent:
        activity.minutes_spent = resource.minutes
    if payload.rating is not None:
        activity.rating = payload.rating
    if payload.difficulty_feedback is not None:
        activity.difficulty_feedback = payload.difficulty_feedback
    if payload.status == "completed":
        from ..models import utcnow

        activity.completed_at = utcnow()
    db.flush()

    outcome = on_resource_progress(db, learner, activity, previous_status)
    revision = serialize_revision(outcome.get("revision"))
    path = outcome.get("path")
    return ActivityResponse(
        resource_id=activity.resource_id,
        status=activity.status,
        rating=activity.rating,
        difficulty_feedback=activity.difficulty_feedback,
        adapted=revision is not None,
        revision=revision,
        path_version=path.version if path else None,
    )


@router.get("/{learner_id}/activities")
def list_activities(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    rows = db.query(Activity).filter(Activity.learner_id == learner.id).all()
    return [
        {
            "resource_id": row.resource_id,
            "status": row.status,
            "minutes_spent": row.minutes_spent,
            "rating": row.rating,
            "difficulty_feedback": row.difficulty_feedback,
            "completed_at": iso(row.completed_at),
        }
        for row in rows
    ]


@router.post("/{learner_id}/feedback", response_model=AdaptationResponse)
def submit_feedback(
    payload: FeedbackRequest,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    graph = get_skill_graph(db)
    if payload.skill_id and payload.skill_id not in graph:
        raise HTTPException(status_code=404, detail="Unknown skill")
    try:
        outcome = on_feedback(
            db,
            learner,
            payload.kind,
            skill_id=payload.skill_id,
            value=payload.value,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    path = outcome["path"]
    return AdaptationResponse(
        headline=outcome["headline"],
        path_version=path.version,
        revision=serialize_revision(outcome["revision"]),
        summary=path.summary or {},
    )
