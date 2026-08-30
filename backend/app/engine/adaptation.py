"""The adaptive learning loop.

Every signal the learner produces - an assessment, a completed resource, a
statement like "I already know CNNs", a change in available hours - runs
through the same pipeline:

    event -> update learner model -> recompute gaps -> regenerate path
          -> diff against the previous version -> store a revision with reasons

The revision record is what lets the product *show* the learner that their
roadmap changed and explain why, instead of silently rewriting it.
"""

from __future__ import annotations

import json
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Activity,
    Assessment,
    FeedbackEvent,
    JobTarget,
    LearningPath,
    PathRevision,
)
from .gap_analysis import Requirement, requirements_for_role, role_title
from .learner_model import (
    add_evidence,
    get_or_create_skill_row,
    record_statement,
    recompute_estimates,
    skill_rows,
)
from .path_planner import build_path, diff_paths, next_best_action
from .skill_graph import SkillGraph, get_skill_graph

logger = logging.getLogger(__name__)

# An assessment below this fraction of the skill target triggers remediation.
REMEDIATION_THRESHOLD = 55.0
# How far a self-report has to exceed a measurement before we distrust related claims.
OVERCLAIM_DELTA = 25.0


# ---------------------------------------------------------------------------
# Requirements: where the "target state" comes from
# ---------------------------------------------------------------------------


def requirements_for_learner(db: Session, learner) -> dict[str, Requirement]:
    """Role requirements, or a pasted job description if the learner adopted one."""
    prefs = learner.preferences or {}
    job_target_id = prefs.get("active_job_target_id")
    if job_target_id:
        job = db.get(JobTarget, job_target_id)
        if job is not None:
            requirements = job_requirements(job)
            if requirements:
                return requirements
    if learner.target_role_id:
        return requirements_for_role(db, learner.target_role_id)
    return {}


def job_requirements(job: JobTarget) -> dict[str, Requirement]:
    requirements: dict[str, Requirement] = {}
    for entry in job.extracted_skills or []:
        skill_id = entry.get("skill_id")
        if not skill_id:
            continue
        importance = float(entry.get("importance", 0.7))
        target = float(entry.get("target", 70 + 15 * importance))
        requirements[skill_id] = Requirement(
            skill_id=skill_id,
            target=min(95.0, target),
            importance=min(1.0, importance),
            origin="job",
        )
    return requirements


def goal_title_for(db: Session, learner) -> str:
    prefs = learner.preferences or {}
    job_target_id = prefs.get("active_job_target_id")
    if job_target_id:
        job = db.get(JobTarget, job_target_id)
        if job is not None and job.title:
            return job.title
    return role_title(db, learner.target_role_id)


# ---------------------------------------------------------------------------
# Remediation state
# ---------------------------------------------------------------------------


def remediation_skills(db: Session, learner) -> set[str]:
    """Skills where recent evidence says the learner needs revision, not new material."""
    result: set[str] = set()
    assessments = db.scalars(
        select(Assessment).where(
            Assessment.learner_id == learner.id, Assessment.status == "completed"
        )
    ).all()
    latest: dict[str, Assessment] = {}
    for assessment in assessments:
        current = latest.get(assessment.skill_id)
        if current is None or (assessment.completed_at or current.completed_at) >= (
            current.completed_at or assessment.completed_at
        ):
            latest[assessment.skill_id] = assessment
    for skill_id, assessment in latest.items():
        if (assessment.estimated_proficiency or 0.0) < REMEDIATION_THRESHOLD:
            result.add(skill_id)

    struggled = db.scalars(
        select(Activity).where(
            Activity.learner_id == learner.id,
            Activity.difficulty_feedback == "too_hard",
        )
    ).all()
    if struggled:
        from ..models import ResourceSkill  # local import avoids a cycle at module load

        links = db.scalars(
            select(ResourceSkill).where(
                ResourceSkill.resource_id.in_([a.resource_id for a in struggled]),
                ResourceSkill.is_primary.is_(True),
            )
        ).all()
        result.update(link.skill_id for link in links)
    return result


# ---------------------------------------------------------------------------
# Path regeneration
# ---------------------------------------------------------------------------


def get_active_path(db: Session, learner) -> LearningPath | None:
    return db.scalar(
        select(LearningPath)
        .where(LearningPath.learner_id == learner.id, LearningPath.is_active.is_(True))
        .order_by(LearningPath.version.desc())
    )


def _phases_equal(a: list[dict], b: list[dict]) -> bool:
    """Structural comparison that ignores volatile progress fields."""

    def strip(phases: list[dict]) -> str:
        reduced = [
            {
                "title": p.get("title"),
                "skills": [s.get("skill_id") for s in p.get("skills", [])],
                "resources": [r.get("resource_id") for r in p.get("resources", [])],
                "practice": (p.get("practice") or {}).get("resource_id"),
                "project": (p.get("project") or {}).get("resource_id"),
            }
            for p in phases
        ]
        return json.dumps(reduced, sort_keys=True)

    return strip(a) == strip(b)


def regenerate_path(
    db: Session,
    learner,
    *,
    trigger: str,
    headline: str,
    extra_changes: list[dict] | None = None,
    force: bool = False,
) -> tuple[LearningPath, PathRevision | None, dict]:
    """Rebuild the roadmap and record what changed.

    Returns (path, revision_or_None, payload). `revision` is None when the new
    roadmap is structurally identical to the previous one - we never fabricate
    a change just because an event fired.
    """
    graph = get_skill_graph(db)
    recompute_estimates(db, learner.id, graph)

    requirements = requirements_for_learner(db, learner)
    if not requirements:
        raise ValueError("No goal set for this learner - cannot generate a path")

    setattr(learner, "_goal_title", goal_title_for(db, learner))
    remediation = remediation_skills(db, learner)
    payload = build_path(db, learner, requirements, graph, remediation_skills=remediation)

    previous = get_active_path(db, learner)
    changes = list(extra_changes or [])

    if previous is not None:
        if not force and _phases_equal(previous.phases or [], payload["phases"]):
            # Refresh stored progress/summary in place, but do not version-bump.
            previous.phases = payload["phases"]
            previous.summary = payload["summary"]
            db.flush()
            db.commit()
            return previous, None, payload
        changes.extend(diff_paths(previous.phases or [], payload["phases"], graph))
        previous.is_active = False
        version = previous.version + 1
    else:
        version = 1

    path = LearningPath(
        id=f"path-{uuid.uuid4().hex[:12]}",
        learner_id=learner.id,
        version=version,
        is_active=True,
        goal_role_id=learner.target_role_id,
        phases=payload["phases"],
        summary=payload["summary"],
        generated_reason=trigger,
    )
    db.add(path)

    revision = None
    if previous is not None or trigger != "initial":
        revision = PathRevision(
            id=f"rev-{uuid.uuid4().hex[:12]}",
            learner_id=learner.id,
            from_version=previous.version if previous else None,
            to_version=version,
            trigger=trigger,
            headline=headline,
            changes=changes,
        )
        db.add(revision)

    db.flush()
    db.commit()
    logger.info(
        "Regenerated path for %s: v%s (trigger=%s, changes=%d)",
        learner.id,
        version,
        trigger,
        len(changes),
    )
    return path, revision, payload


def log_event(
    db: Session, learner, event_type: str, skill_id: str | None, payload: dict
) -> FeedbackEvent:
    event = FeedbackEvent(
        learner_id=learner.id, event_type=event_type, skill_id=skill_id, payload=payload
    )
    db.add(event)
    db.flush()
    return event


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------


def _challenge_overclaimed_dependents(
    db: Session, learner, graph: SkillGraph, skill_id: str, measured: float
) -> list[str]:
    """A failed prerequisite makes unverified claims about dependents suspect.

    If a learner said they know CNNs but just measured 40% on backpropagation,
    the CNN self-report is softened (never below the measurement) and the
    reason is written into the evidence trail.
    """
    touched: list[str] = []
    rows = skill_rows(db, learner.id)
    for dependent in graph.dependents.get(skill_id, []):
        row = rows.get(dependent)
        if row is None or row.assessed is not None or row.self_reported is None:
            continue
        if row.self_reported - measured < OVERCLAIM_DELTA:
            continue
        softened = max(measured, row.self_reported * 0.8)
        if softened >= row.self_reported:
            continue
        row.self_reported = round(softened, 1)
        add_evidence(
            row,
            "adjusted",
            f"Softened after a {int(measured)}% result on {graph.name(skill_id)}, "
            f"which this skill depends on",
        )
        touched.append(dependent)
    db.flush()
    return touched


def on_assessment_completed(db: Session, learner, assessment: Assessment, result: dict) -> dict:
    """Fold an assessment result into the learner model and adapt the roadmap."""
    graph = get_skill_graph(db)
    skill_name = graph.name(assessment.skill_id)
    proficiency = float(result["estimated_proficiency"])

    row = get_or_create_skill_row(db, learner.id, assessment.skill_id)
    previous_estimate = row.estimated
    row.assessed = proficiency
    detail = (
        f"Adaptive assessment: {int(result['score'])}% over {result['question_count']} questions"
    )
    if result.get("weak_topics"):
        detail += f"; weak on {', '.join(result['weak_topics'])}"
    add_evidence(row, "assessment", detail)

    softened = []
    if proficiency < REMEDIATION_THRESHOLD:
        softened = _challenge_overclaimed_dependents(
            db, learner, graph, assessment.skill_id, proficiency
        )

    log_event(
        db,
        learner,
        "assessment_completed",
        assessment.skill_id,
        {
            "score": result["score"],
            "estimated_proficiency": proficiency,
            "weak_topics": result.get("weak_topics", []),
        },
    )

    delta = proficiency - previous_estimate
    if proficiency < REMEDIATION_THRESHOLD:
        headline = (
            f"{skill_name} came in at {int(proficiency)}% - revision inserted before "
            "anything that depends on it."
        )
    elif delta >= 10:
        headline = f"{skill_name} measured higher than reported ({int(proficiency)}%) - roadmap shortened."
    else:
        headline = f"{skill_name} confirmed at {int(proficiency)}%."

    extra_changes = [
        {
            "kind": "evidence",
            "skill_id": assessment.skill_id,
            "name": skill_name,
            "detail": (
                f"{skill_name} proficiency updated from {int(previous_estimate)}% to "
                f"{int(proficiency)}% based on assessment evidence."
            ),
        }
    ]
    for weak in result.get("weak_topics", []):
        extra_changes.append(
            {
                "kind": "weakness",
                "skill_id": assessment.skill_id,
                "name": skill_name,
                "detail": f"Weak area detected: {weak}.",
            }
        )
    for dependent in softened:
        extra_changes.append(
            {
                "kind": "evidence",
                "skill_id": dependent,
                "name": graph.name(dependent),
                "detail": (
                    f"Confidence in your {graph.name(dependent)} self-report lowered - it builds "
                    f"on {skill_name}."
                ),
            }
        )

    path, revision, payload = regenerate_path(
        db,
        learner,
        trigger="assessment_completed",
        headline=headline,
        extra_changes=extra_changes,
    )
    return {
        "path": path,
        "revision": revision,
        "payload": payload,
        "headline": headline,
    }


def on_resource_progress(db: Session, learner, activity: Activity, previous_status: str) -> dict:
    """Completing a resource is evidence; it can also finish a phase."""
    if activity.status != "completed" or previous_status == "completed":
        # Starting something never restructures the roadmap.
        recompute_estimates(db, learner.id, get_skill_graph(db))
        db.commit()
        return {"path": None, "revision": None, "payload": None, "headline": None}

    from ..models import Resource

    resource = db.get(Resource, activity.resource_id)
    title = resource.title if resource else activity.resource_id
    log_event(db, learner, "resource_completed", None, {"resource_id": activity.resource_id})

    graph = get_skill_graph(db)
    rows = skill_rows(db, learner.id)
    if resource is not None:
        for link in resource.skills:
            row = rows.get(link.skill_id) or get_or_create_skill_row(db, learner.id, link.skill_id)
            add_evidence(row, "completion", f"Completed {title}")

    path, revision, payload = regenerate_path(
        db,
        learner,
        trigger="resource_completed",
        headline=f"Progress recorded for {title}.",
    )
    return {"path": path, "revision": revision, "payload": payload, "headline": None}


FEEDBACK_KINDS = {
    "already_known",
    "too_easy",
    "too_hard",
    "not_interested",
    "availability_change",
    "goal_change",
}


def on_feedback(
    db: Session,
    learner,
    kind: str,
    *,
    skill_id: str | None = None,
    value: float | None = None,
    note: str = "",
) -> dict:
    """Apply a learner-supplied signal and adapt."""
    graph = get_skill_graph(db)
    if kind not in FEEDBACK_KINDS:
        raise ValueError(f"Unknown feedback kind: {kind}")

    headline = ""
    extra_changes: list[dict] = []

    if kind == "already_known":
        if not skill_id or skill_id not in graph:
            raise ValueError("already_known requires a known skill_id")
        level = value if value is not None else 80.0
        record_statement(
            db, learner.id, skill_id, level, note or "Told the assistant they already know this"
        )
        headline = f"{graph.name(skill_id)} marked as already known - roadmap shortened."
        extra_changes.append(
            {
                "kind": "evidence",
                "skill_id": skill_id,
                "name": graph.name(skill_id),
                "detail": (
                    f"You reported existing {graph.name(skill_id)} knowledge, so it is no longer "
                    "taught from scratch."
                ),
            }
        )

    elif kind == "too_easy":
        if not skill_id or skill_id not in graph:
            raise ValueError("too_easy requires a known skill_id")
        row = get_or_create_skill_row(db, learner.id, skill_id)
        row.self_reported = min(100.0, (row.self_reported or row.estimated) + 15.0)
        add_evidence(row, "statement", "Reported the material as too easy")
        headline = f"Difficulty raised for {graph.name(skill_id)}."

    elif kind == "too_hard":
        if not skill_id or skill_id not in graph:
            raise ValueError("too_hard requires a known skill_id")
        row = get_or_create_skill_row(db, learner.id, skill_id)
        row.self_reported = max(0.0, (row.self_reported or row.estimated) - 15.0)
        add_evidence(row, "statement", "Reported the material as too difficult")
        headline = f"Easier material and revision added for {graph.name(skill_id)}."

    elif kind == "not_interested":
        prefs = dict(learner.preferences or {})
        avoid = set(prefs.get("avoid_skills", []))
        if skill_id:
            avoid.add(skill_id)
        prefs["avoid_skills"] = sorted(avoid)
        learner.preferences = prefs
        headline = "Preference noted - required skills stay, optional emphasis reduced."

    elif kind == "availability_change":
        if value is None:
            raise ValueError("availability_change requires a value in hours per week")
        learner.weekly_hours = max(1.0, float(value))
        headline = f"Schedule rebuilt for {learner.weekly_hours:g} hours per week."
        extra_changes.append(
            {
                "kind": "schedule",
                "skill_id": None,
                "name": None,
                "detail": f"Weekly availability changed to {learner.weekly_hours:g} hours.",
            }
        )

    elif kind == "goal_change":
        if not note:
            raise ValueError("goal_change requires the new role id in `note`")
        learner.target_role_id = note
        prefs = dict(learner.preferences or {})
        prefs.pop("active_job_target_id", None)
        learner.preferences = prefs
        headline = f"Goal changed to {role_title(db, note)} - roadmap regenerated."

    log_event(db, learner, kind, skill_id, {"value": value, "note": note})
    db.flush()

    path, revision, payload = regenerate_path(
        db,
        learner,
        trigger=kind,
        headline=headline,
        extra_changes=extra_changes,
        force=kind in {"availability_change", "goal_change"},
    )
    return {"path": path, "revision": revision, "payload": payload, "headline": headline}


def current_state(db: Session, learner) -> dict:
    """Everything the dashboard and the assistant need, computed once."""
    graph = get_skill_graph(db)
    path = get_active_path(db, learner)
    requirements = requirements_for_learner(db, learner)
    setattr(learner, "_goal_title", goal_title_for(db, learner))

    if path is None:
        payload = build_path(
            db, learner, requirements, graph, remediation_skills=remediation_skills(db, learner)
        )
        phases = payload["phases"]
        report = payload["report"]
        summary = payload["summary"]
    else:
        from .gap_analysis import analyze_gaps, expand_with_prerequisites
        from .learner_model import proficiency_map

        proficiency = proficiency_map(db, learner.id, graph)
        rows = skill_rows(db, learner.id)
        confidence = {sid: row.confidence for sid, row in rows.items()}
        report = analyze_gaps(
            expand_with_prerequisites(requirements, graph), proficiency, graph, confidence
        )
        phases = path.phases or []
        summary = path.summary or {}

    return {
        "path": path,
        "phases": phases,
        "summary": summary,
        "report": report,
        "graph": graph,
        "next_action": next_best_action(db, learner, phases, report),
        "goal_title": goal_title_for(db, learner),
    }
