"""Resource recommendation and ranking.

Scoring is deterministic and fully transparent: every recommendation carries
the six weighted components that produced it, so the UI can show exactly why a
resource was chosen. The LLM never picks resources - at most it rewrites these
component facts into prose.

    score = skill gap relevance (30)
          + goal relevance      (20)
          + prerequisite fit    (15)
          + difficulty fit      (15)
          + preference fit      (10)
          + time fit            (10)
          + quality/continuity adjustments
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, Resource, ResourceSkill
from .gap_analysis import GapItem
from .skill_graph import SkillGraph

WEIGHTS = {
    "skill_gap": 30.0,
    "goal_relevance": 20.0,
    "prerequisite_fit": 15.0,
    "difficulty_fit": 15.0,
    "preference_fit": 10.0,
    "time_fit": 10.0,
}

COMPONENT_LABELS = {
    "skill_gap": "Skill gap relevance",
    "goal_relevance": "Goal relevance",
    "prerequisite_fit": "Prerequisite fit",
    "difficulty_fit": "Difficulty fit",
    "preference_fit": "Format preference",
    "time_fit": "Time fit",
}


@dataclass
class ScoredResource:
    resource_id: str
    title: str
    description: str
    type: str
    provider: str
    url: str
    difficulty: int
    minutes: int
    learning_format: str
    cost: str
    provenance: str
    is_remediation: bool
    primary_skill_id: str
    primary_skill_name: str
    coverage: float
    score: float
    components: dict[str, float] = field(default_factory=dict)
    adjustments: dict[str, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    status: str = "not_started"

    def to_dict(self) -> dict:
        return asdict(self)


def _difficulty_fit(resource_difficulty: int, skill_difficulty: int, current: float) -> float:
    """Prefer material pitched just above where the learner currently is."""
    if current < 20:
        ideal = max(1, skill_difficulty - 1)
    elif current < 55:
        ideal = skill_difficulty
    else:
        ideal = min(5, skill_difficulty + 1)
    return math.exp(-((resource_difficulty - ideal) ** 2) / 2.0)


def _time_fit(minutes: int, weekly_hours: float) -> float:
    """A resource that cannot fit inside a week of study is a worse fit."""
    weekly_minutes = max(60.0, weekly_hours * 60.0)
    if minutes <= weekly_minutes:
        # Slight preference for substantial-but-manageable items over trivia.
        ratio = minutes / weekly_minutes
        return 0.75 + 0.25 * min(1.0, ratio / 0.6) if ratio < 0.6 else 1.0
    return max(0.2, weekly_minutes / minutes)


def _preference_fit(resource_format: str, preferred: list[str]) -> float:
    if not preferred:
        return 0.75
    if resource_format in preferred:
        return 1.0
    if resource_format == "mixed":
        return 0.7
    return 0.45


def _reasons_from(
    components: dict[str, float],
    adjustments: dict[str, float],
    resource: Resource,
    skill_name: str,
    gap: GapItem | None,
) -> list[str]:
    reasons: list[str] = []
    top = sorted(components.items(), key=lambda kv: -kv[1])[:2]
    for key, value in top:
        if value < 1:
            continue
        if key == "skill_gap" and gap is not None:
            reasons.append(
                f"Directly targets your {int(gap.gap)}-point gap in {skill_name} "
                f"(you are at {int(gap.current)}%, target {int(gap.target)}%)."
            )
        elif key == "goal_relevance":
            reasons.append(f"{skill_name} is a high-weight requirement for your goal.")
        elif key == "difficulty_fit":
            reasons.append(
                f"Pitched at difficulty {resource.difficulty}/5, which matches your current level in {skill_name}."
            )
        elif key == "prerequisite_fit":
            reasons.append(f"You already meet the prerequisites for {skill_name}.")
        elif key == "preference_fit":
            reasons.append(f"Matches your preferred {resource.learning_format} format.")
        elif key == "time_fit":
            reasons.append(
                f"About {resource.minutes} minutes, which fits inside your weekly study budget."
            )
    if adjustments.get("remediation"):
        reasons.append("Short, targeted revision chosen because your last assessment flagged this area.")
    if adjustments.get("continuity"):
        reasons.append("You already started this - finishing it is the fastest win.")
    return reasons


def score_resources(
    db: Session,
    *,
    learner,
    skill_ids: list[str],
    gaps: dict[str, GapItem],
    graph: SkillGraph,
    proficiency: dict[str, float],
    limit: int = 3,
    remediation_skills: set[str] | None = None,
    types: set[str] | None = None,
    max_difficulty: int | None = None,
    remediation_only: bool = False,
    exclude_resource_ids: set[str] | None = None,
    include_completed: bool = False,
) -> list[ScoredResource]:
    """Rank resources covering `skill_ids`, best first."""
    if not skill_ids:
        return []
    remediation_skills = remediation_skills or set()
    exclude_resource_ids = exclude_resource_ids or set()

    links = db.scalars(select(ResourceSkill).where(ResourceSkill.skill_id.in_(skill_ids))).all()
    if not links:
        return []
    resource_ids = {link.resource_id for link in links} - exclude_resource_ids
    if not resource_ids:
        return []

    resources = {
        r.id: r for r in db.scalars(select(Resource).where(Resource.id.in_(resource_ids))).all()
    }
    if types:
        resources = {rid: r for rid, r in resources.items() if r.type in types}
    if max_difficulty is not None:
        resources = {
            rid: r for rid, r in resources.items() if r.difficulty <= max_difficulty
        }
    if remediation_only:
        resources = {rid: r for rid, r in resources.items() if r.is_remediation}

    activities = {
        a.resource_id: a
        for a in db.scalars(
            select(Activity).where(Activity.learner_id == learner.id)
        ).all()
    }

    preferred_formats = list((learner.preferences or {}).get("formats", []))
    weekly_hours = float(learner.weekly_hours or 6.0)

    # Best link per (resource, requested skill) - a resource may cover several.
    best_link: dict[str, ResourceSkill] = {}
    for link in links:
        if link.resource_id not in resources:
            continue
        current = best_link.get(link.resource_id)
        if current is None or link.coverage > current.coverage:
            best_link[link.resource_id] = link

    scored: list[ScoredResource] = []
    for resource_id, link in best_link.items():
        resource = resources[resource_id]
        activity = activities.get(resource_id)
        if activity and activity.status == "completed" and not include_completed:
            continue

        skill_id = link.skill_id
        gap = gaps.get(skill_id)
        node = graph.get(skill_id)
        if node is None:
            continue

        current = proficiency.get(skill_id, 0.0)
        gap_ratio = (gap.gap / max(gap.target, 1.0)) if gap else 0.5
        importance = gap.importance if gap else 0.5
        readiness = graph.readiness(skill_id, proficiency)

        raw = {
            "skill_gap": link.coverage * gap_ratio,
            "goal_relevance": importance,
            "prerequisite_fit": readiness,
            "difficulty_fit": _difficulty_fit(resource.difficulty, node.difficulty, current),
            "preference_fit": _preference_fit(resource.learning_format, preferred_formats),
            "time_fit": _time_fit(resource.minutes, weekly_hours),
        }
        components = {k: round(WEIGHTS[k] * v, 2) for k, v in raw.items()}

        adjustments: dict[str, float] = {}
        adjustments["quality"] = round(5.0 * resource.quality, 2)
        if skill_id in remediation_skills and resource.is_remediation:
            adjustments["remediation"] = 12.0
        if activity and activity.status == "in_progress":
            adjustments["continuity"] = 6.0
        if activity and activity.rating is not None and activity.rating <= 2:
            adjustments["low_rating"] = -12.0
        if activity and activity.difficulty_feedback == "too_hard" and resource.difficulty >= 4:
            adjustments["too_hard"] = -8.0

        total = round(sum(components.values()) + sum(adjustments.values()), 2)

        scored.append(
            ScoredResource(
                resource_id=resource.id,
                title=resource.title,
                description=resource.description,
                type=resource.type,
                provider=resource.provider,
                url=resource.url,
                difficulty=resource.difficulty,
                minutes=resource.minutes,
                learning_format=resource.learning_format,
                cost=resource.cost,
                provenance=resource.provenance,
                is_remediation=resource.is_remediation,
                primary_skill_id=skill_id,
                primary_skill_name=node.name,
                coverage=round(link.coverage, 2),
                score=total,
                components=components,
                adjustments=adjustments,
                reasons=_reasons_from(components, adjustments, resource, node.name, gap),
                status=activity.status if activity else "not_started",
            )
        )

    scored.sort(key=lambda s: -s.score)
    return scored[:limit]
