"""Skill gap analysis.

    required skills for the goal  -  what the learner can already do  =  gaps

The output is not just a list of missing skills. Each gap carries a priority
that combines how big it is, how much the goal depends on it, how many other
required skills it unlocks, and whether the learner is ready to start it now.
That ranking is what drives both the roadmap and the next-best-action.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Role, RoleSkill
from .learner_model import PREREQ_THRESHOLD
from .skill_graph import SkillGraph

# A prerequisite that is not itself a stated role requirement still has to be
# learned. It inherits a fraction of its dependent's target.
PREREQ_TARGET_RATIO = 0.75
PREREQ_IMPORTANCE_RATIO = 0.6
MIN_PREREQ_TARGET = 45


@dataclass
class Requirement:
    skill_id: str
    target: float
    importance: float
    origin: str = "goal"  # goal | prerequisite | job


@dataclass
class GapItem:
    skill_id: str
    name: str
    category: str
    description: str
    difficulty: int
    estimated_hours: float
    current: float
    target: float
    gap: float
    importance: float
    priority: float
    status: str  # mastered | on_track | weak | missing
    readiness: float
    confidence: float
    origin: str
    blockers: list[dict] = field(default_factory=list)
    unlocks: list[str] = field(default_factory=list)
    unlock_count: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class GapReport:
    items: list[GapItem]
    goal_coverage: float
    mastered: list[str]
    on_track: list[str]
    weak: list[str]
    missing: list[str]
    priority_gaps: list[GapItem]
    blocked: list[GapItem]

    def by_id(self) -> dict[str, GapItem]:
        return {item.skill_id: item for item in self.items}

    def to_dict(self) -> dict:
        return {
            "items": [i.to_dict() for i in self.items],
            "goal_coverage": self.goal_coverage,
            "mastered": self.mastered,
            "on_track": self.on_track,
            "weak": self.weak,
            "missing": self.missing,
            "priority_gaps": [i.to_dict() for i in self.priority_gaps],
            "blocked": [i.to_dict() for i in self.blocked],
        }


def requirements_for_role(db: Session, role_id: str) -> dict[str, Requirement]:
    rows = db.scalars(select(RoleSkill).where(RoleSkill.role_id == role_id)).all()
    return {
        row.skill_id: Requirement(
            skill_id=row.skill_id,
            target=float(row.target_proficiency),
            importance=float(row.importance),
            origin="goal",
        )
        for row in rows
    }


def role_title(db: Session, role_id: str | None) -> str:
    if not role_id:
        return "your goal"
    role = db.get(Role, role_id)
    return role.title if role else "your goal"


def expand_with_prerequisites(
    requirements: dict[str, Requirement], graph: SkillGraph
) -> dict[str, Requirement]:
    """Pull in every transitive prerequisite of the stated requirements.

    Without this step a roadmap could ask a learner to start Transformers
    before they have ever trained a neural network.
    """
    expanded = dict(requirements)
    queue = list(requirements.values())
    while queue:
        req = queue.pop()
        for prereq in graph.prereqs_of(req.skill_id):
            target = max(MIN_PREREQ_TARGET, req.target * PREREQ_TARGET_RATIO)
            importance = req.importance * PREREQ_IMPORTANCE_RATIO
            current = expanded.get(prereq)
            if current is None:
                new_req = Requirement(
                    skill_id=prereq,
                    target=round(target, 1),
                    importance=round(min(1.0, importance), 3),
                    origin="prerequisite",
                )
                expanded[prereq] = new_req
                queue.append(new_req)
            else:
                # Keep the strictest requirement discovered along any path.
                raised = False
                if target > current.target:
                    current.target = round(target, 1)
                    raised = True
                if importance > current.importance:
                    current.importance = round(min(1.0, importance), 3)
                    raised = True
                if raised:
                    queue.append(current)
    return expanded


def classify(current: float, target: float) -> str:
    if current >= target:
        return "mastered"
    if current >= target * 0.75:
        return "on_track"
    if current > 5:
        return "weak"
    return "missing"


def analyze_gaps(
    requirements: dict[str, Requirement],
    proficiency: dict[str, float],
    graph: SkillGraph,
    confidence: dict[str, float] | None = None,
) -> GapReport:
    confidence = confidence or {}
    required_ids = set(requirements)
    items: list[GapItem] = []

    for skill_id, req in requirements.items():
        node = graph.get(skill_id)
        if node is None:
            continue
        current = round(proficiency.get(skill_id, 0.0), 1)
        gap = max(0.0, req.target - current)
        status = classify(current, req.target)
        readiness = graph.readiness(skill_id, proficiency)
        missing_prereqs = graph.missing_prerequisites(skill_id, proficiency, PREREQ_THRESHOLD)
        unlocked = graph.unlocks(skill_id, within=required_ids)

        # Priority: size of the gap, weighted by how much the goal needs it,
        # amplified by downstream leverage, damped when not yet startable.
        gap_ratio = gap / max(req.target, 1.0)
        leverage = 1.0 + 0.12 * len(unlocked)
        readiness_factor = 0.55 + 0.45 * readiness
        priority = gap_ratio * req.importance * leverage * readiness_factor * 100

        items.append(
            GapItem(
                skill_id=skill_id,
                name=node.name,
                category=node.category,
                description=node.description,
                difficulty=node.difficulty,
                estimated_hours=node.estimated_hours,
                current=current,
                target=round(req.target, 1),
                gap=round(gap, 1),
                importance=round(req.importance, 3),
                priority=round(priority, 2),
                status=status,
                readiness=round(readiness, 3),
                confidence=round(confidence.get(skill_id, 0.2), 2),
                origin=req.origin,
                blockers=[
                    {
                        "skill_id": p,
                        "name": graph.name(p),
                        "current": round(proficiency.get(p, 0.0), 1),
                    }
                    for p in missing_prereqs
                ],
                # Nearest-first: the skills this immediately opens up are the
                # informative ones, not whichever sort alphabetically first.
                unlocks=[
                    graph.name(u)
                    for u in sorted(unlocked, key=lambda s: (graph.depth(s), graph.name(s)))
                ],
                unlock_count=len(unlocked),
            )
        )

    items.sort(key=lambda i: (-i.priority, -i.importance, i.skill_id))

    # Weighted coverage of the goal: how much of what the role needs is in place.
    weighted_have = sum(min(i.current, i.target) * i.importance for i in items)
    weighted_need = sum(i.target * i.importance for i in items)
    coverage = round(100.0 * weighted_have / weighted_need, 1) if weighted_need else 0.0

    return GapReport(
        items=items,
        goal_coverage=coverage,
        mastered=[i.skill_id for i in items if i.status == "mastered"],
        on_track=[i.skill_id for i in items if i.status == "on_track"],
        weak=[i.skill_id for i in items if i.status == "weak"],
        missing=[i.skill_id for i in items if i.status == "missing"],
        priority_gaps=[i for i in items if i.status != "mastered"][:6],
        blocked=[i for i in items if i.blockers and i.status != "mastered"],
    )
