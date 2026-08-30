"""The learner model: how the system forms and updates its belief about skill.

Three channels feed one number:

    self_reported  -> what the learner claims
    assessed       -> what an adaptive assessment measured
    completion     -> what finishing resources implies

They are blended into `estimated`, which is the only value the planner reads.
Self-reports are discounted (people reliably overestimate), assessments
dominate once available, and the skill graph adds a fourth, weaker signal:
being credibly good at a skill implies some competence in its prerequisites.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, LearnerSkill, ResourceSkill
from .skill_graph import SkillGraph

logger = logging.getLogger(__name__)

# Weight given to a self-report when no assessment exists. People overestimate,
# so we shade claims down rather than taking them at face value.
SELF_REPORT_DISCOUNT = 0.88
# Once assessed, the measurement carries most of the weight.
ASSESSED_WEIGHT = 0.75
SELF_WEIGHT_WITH_ASSESSMENT = 0.25
# A completed resource contributes coverage * this many points, capped below.
COMPLETION_POINTS = 22.0
COMPLETION_CAP = 55.0
# A skill at proficiency p implies at least p * this in its direct prerequisites.
PREREQ_IMPLICATION = 0.7
# Below this, a prerequisite is treated as a blocker.
PREREQ_THRESHOLD = 45.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_or_create_skill_row(db: Session, learner_id: str, skill_id: str) -> LearnerSkill:
    row = db.scalar(
        select(LearnerSkill).where(
            LearnerSkill.learner_id == learner_id, LearnerSkill.skill_id == skill_id
        )
    )
    if row is None:
        row = LearnerSkill(
            learner_id=learner_id,
            skill_id=skill_id,
            estimated=0.0,
            confidence=0.2,
            evidence=[],
        )
        db.add(row)
        db.flush()
    return row


def skill_rows(db: Session, learner_id: str) -> dict[str, LearnerSkill]:
    rows = db.scalars(select(LearnerSkill).where(LearnerSkill.learner_id == learner_id)).all()
    return {row.skill_id: row for row in rows}


def add_evidence(row: LearnerSkill, kind: str, detail: str) -> None:
    evidence = list(row.evidence or [])
    evidence.append({"type": kind, "detail": detail, "at": _now_iso()})
    # Keep the trail bounded; the most recent entries are the informative ones.
    row.evidence = evidence[-12:]


def record_self_report(
    db: Session, learner_id: str, skill_id: str, value: float, detail: str = "Stated during onboarding"
) -> LearnerSkill:
    row = get_or_create_skill_row(db, learner_id, skill_id)
    row.self_reported = max(0.0, min(100.0, float(value)))
    add_evidence(row, "self_report", f"{detail} ({int(row.self_reported)}%)")
    return row


def record_assessment(
    db: Session, learner_id: str, skill_id: str, measured: float, detail: str
) -> LearnerSkill:
    row = get_or_create_skill_row(db, learner_id, skill_id)
    row.assessed = max(0.0, min(100.0, float(measured)))
    add_evidence(row, "assessment", detail)
    return row


def record_statement(
    db: Session, learner_id: str, skill_id: str, value: float, detail: str
) -> LearnerSkill:
    """An explicit claim made to the assistant, e.g. "I already know CNNs"."""
    row = get_or_create_skill_row(db, learner_id, skill_id)
    # A statement is a self-report, but we keep the higher of the two so that
    # telling the assistant you know something is never *worse* than silence.
    row.self_reported = max(row.self_reported or 0.0, max(0.0, min(100.0, float(value))))
    add_evidence(row, "statement", detail)
    return row


def completion_signal(db: Session, learner_id: str) -> dict[str, float]:
    """Points implied by completed resources, per skill."""
    completed = db.scalars(
        select(Activity).where(
            Activity.learner_id == learner_id, Activity.status == "completed"
        )
    ).all()
    if not completed:
        return {}
    resource_ids = [a.resource_id for a in completed]
    links = db.scalars(
        select(ResourceSkill).where(ResourceSkill.resource_id.in_(resource_ids))
    ).all()
    signal: dict[str, float] = {}
    for link in links:
        signal[link.skill_id] = signal.get(link.skill_id, 0.0) + link.coverage * COMPLETION_POINTS
    return {k: min(COMPLETION_CAP, v) for k, v in signal.items()}


def _blend(
    self_reported: float | None, assessed: float | None, completion: float
) -> tuple[float, float]:
    """Return (estimated, confidence)."""
    discounted_self = (self_reported or 0.0) * SELF_REPORT_DISCOUNT

    if assessed is not None:
        base = ASSESSED_WEIGHT * assessed + SELF_WEIGHT_WITH_ASSESSMENT * discounted_self
        # Study done after the assessment still counts, at half weight.
        estimated = base + completion * 0.5
        confidence = 0.9
    elif self_reported is not None:
        estimated = discounted_self + completion * 0.6
        confidence = 0.5 if completion > 0 else 0.45
    elif completion > 0:
        estimated = completion
        confidence = 0.4
    else:
        estimated = 0.0
        confidence = 0.2

    return max(0.0, min(100.0, estimated)), confidence


def recompute_estimates(db: Session, learner_id: str, graph: SkillGraph) -> dict[str, float]:
    """Refresh every `estimated` value for a learner and return the map.

    Called after any event that can move the model: onboarding, assessment,
    resource completion, or an explicit statement to the assistant.
    """
    rows = skill_rows(db, learner_id)
    completion = completion_signal(db, learner_id)

    # Make sure any skill with a completion signal has a row to hold it.
    for skill_id in completion:
        if skill_id not in rows and skill_id in graph:
            rows[skill_id] = get_or_create_skill_row(db, learner_id, skill_id)

    estimates: dict[str, float] = {}
    for skill_id, row in rows.items():
        estimated, confidence = _blend(row.self_reported, row.assessed, completion.get(skill_id, 0.0))
        row.estimated = round(estimated, 1)
        row.confidence = confidence
        estimates[skill_id] = row.estimated

    # Prerequisite implication: strong evidence on a skill implies a floor on
    # everything it depends on. Applied only where we have no direct evidence,
    # and never above the implied ceiling.
    implied = _implied_floors(estimates, graph)
    for skill_id, floor in implied.items():
        if skill_id not in graph:
            continue
        row = rows.get(skill_id)
        if row is None:
            row = get_or_create_skill_row(db, learner_id, skill_id)
            rows[skill_id] = row
        if row.assessed is not None:
            continue  # measured evidence always wins
        if row.estimated >= floor:
            continue
        row.estimated = round(floor, 1)
        row.confidence = max(row.confidence, 0.3)
        estimates[skill_id] = row.estimated
        if not any(e.get("type") == "inferred" for e in (row.evidence or [])[-3:]):
            add_evidence(
                row,
                "inferred",
                "Implied by your proficiency in skills that build on this one",
            )

    db.flush()
    return estimates


def _implied_floors(estimates: dict[str, float], graph: SkillGraph) -> dict[str, float]:
    """Propagate proficiency backwards down the prerequisite chain."""
    floors: dict[str, float] = {}
    # Process deepest-first so implications cascade all the way to the roots.
    ordered = sorted(estimates.keys(), key=lambda s: -graph.depth(s) if s in graph else 0)
    working = dict(estimates)
    for skill_id in ordered:
        value = working.get(skill_id, 0.0)
        if value <= 0:
            continue
        for prereq in graph.prereqs_of(skill_id):
            implied = value * PREREQ_IMPLICATION
            if implied > floors.get(prereq, 0.0):
                floors[prereq] = implied
            if implied > working.get(prereq, 0.0):
                working[prereq] = implied
    return floors


def proficiency_map(db: Session, learner_id: str, graph: SkillGraph) -> dict[str, float]:
    """Current estimated proficiency for every skill (0 when unknown)."""
    rows = skill_rows(db, learner_id)
    return {skill_id: rows[skill_id].estimated if skill_id in rows else 0.0 for skill_id in graph.nodes}


def skill_detail(row: LearnerSkill | None) -> dict:
    if row is None:
        return {
            "self_reported": None,
            "assessed": None,
            "estimated": 0.0,
            "confidence": 0.2,
            "evidence": [],
        }
    return {
        "self_reported": row.self_reported,
        "assessed": row.assessed,
        "estimated": row.estimated,
        "confidence": row.confidence,
        "evidence": list(row.evidence or []),
    }


def recently_improved(db: Session, learner_id: str, limit: int = 5) -> list[dict]:
    """Skills whose evidence trail shows a recent measured or completed gain."""
    rows = skill_rows(db, learner_id)
    scored: list[tuple[str, str, float]] = []
    for skill_id, row in rows.items():
        evidence = list(row.evidence or [])
        if not evidence:
            continue
        latest = evidence[-1]
        if latest.get("type") in {"assessment", "completion"} and row.estimated > 0:
            scored.append((skill_id, latest.get("at", ""), row.estimated))
    scored.sort(key=lambda item: item[1], reverse=True)
    return [{"skill_id": sid, "at": at, "estimated": est} for sid, at, est in scored[:limit]]
