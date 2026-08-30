"""Learning path generation.

Takes the gap report and turns it into an ordered, time-boxed roadmap:

    phase -> skills -> resources -> practice -> project -> assessment -> milestone

Ordering is a topological sort of the prerequisite graph, tie-broken by gap
priority, so the path is always valid: nothing appears before what it depends
on, and anything the learner has already mastered is dropped rather than
re-taught.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, Question
from .explain import explain_phase, explain_skip
from .gap_analysis import GapItem, GapReport, Requirement, analyze_gaps, expand_with_prerequisites
from .learner_model import proficiency_map, skill_rows
from .recommender import ScoredResource, score_resources
from .skill_graph import SkillGraph

logger = logging.getLogger(__name__)

MAX_SKILLS_PER_PHASE = 4
TARGET_PHASE_COUNT = 9
RESOURCES_PER_SKILL = 2
LEARNING_TYPES = {"course", "video", "article", "documentation", "tutorial", "book"}
# Only the capstone project is authored at difficulty 5; it is reserved for the
# final phase rather than being consumed as a mid-path project.
CAPSTONE_DIFFICULTY = 5

CATEGORY_THEMES = {
    "Programming": "Foundations",
    "Engineering Practice": "Engineering Practice",
    "Mathematics": "Mathematical Foundations",
    "Data": "Working with Data",
    "Machine Learning": "Machine Learning Core",
    "Deep Learning": "Deep Learning",
    "NLP": "Language & Text",
    "Generative AI": "Generative AI",
    "Deployment": "Production & Deployment",
}

# Curricular stage per category. This is what makes the roadmap read like a
# course rather than a topologically-valid shuffle: within the constraints of
# the prerequisite graph, earlier stages are always emitted first.
CATEGORY_STAGE = {
    "Programming": 0,
    "Mathematics": 1,
    "Data": 2,
    "Engineering Practice": 3,
    "Machine Learning": 4,
    "Deep Learning": 5,
    "NLP": 6,
    "Generative AI": 7,
    "Deployment": 8,
}
DEFAULT_STAGE = 5


def _hours_needed(gap: GapItem) -> float:
    """Remaining study hours for a skill, scaled by how much of it is missing."""
    ratio = gap.gap / max(gap.target, 1.0)
    return round(gap.estimated_hours * (0.35 + 0.65 * ratio), 1)


def _phase_title(skills: list[GapItem]) -> str:
    """Short, scannable phase name. Full skill list is shown under it in the UI."""
    names = [s.name.split(" (")[0] for s in skills]
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} & {names[1]}"
    return f"{names[0]}, {names[1]} +{len(names) - 2} more"


def _milestone(skills: list[GapItem], project: ScoredResource | None) -> str:
    names = [s.name for s in skills]
    if project:
        return f"Ship {project.title} using {', '.join(names)}."
    lead = names[0]
    return f"Able to apply {lead} independently on a realistic problem."


def _skills_with_questions(db: Session) -> set[str]:
    rows = db.scalars(select(Question.skill_id).distinct()).all()
    return set(rows)


def _group_into_phases(ordered: list[GapItem], *, weekly_hours: float) -> list[list[GapItem]]:
    """Split the ordered skill list into a readable number of phases.

    Two passes: cut at category boundaries and size limits first, then merge
    the smallest adjacent pairs until the roadmap is a digestible length.
    Merging adjacent groups can never break prerequisite ordering, because the
    order within and between groups is preserved.
    """
    if not ordered:
        return []

    budget = weekly_hours * 4.0
    groups: list[list[GapItem]] = []
    current: list[GapItem] = []
    current_hours = 0.0
    current_category: str | None = None

    for item in ordered:
        hours = _hours_needed(item)
        should_break = current and (
            len(current) >= MAX_SKILLS_PER_PHASE
            or item.category != current_category
            or current_hours + hours > budget
        )
        if should_break:
            groups.append(current)
            current, current_hours = [], 0.0
        current.append(item)
        current_hours += hours
        current_category = item.category
    if current:
        groups.append(current)

    while len(groups) > TARGET_PHASE_COUNT:
        best_index, best_hours = None, None
        for index in range(len(groups) - 1):
            combined = groups[index] + groups[index + 1]
            if len(combined) > MAX_SKILLS_PER_PHASE:
                continue
            hours = sum(_hours_needed(g) for g in combined)
            if best_hours is None or hours < best_hours:
                best_index, best_hours = index, hours
        if best_index is None:
            break  # Nothing can merge without exceeding the size cap.
        groups[best_index : best_index + 2] = [groups[best_index] + groups[best_index + 1]]

    return groups


def build_path(
    db: Session,
    learner,
    requirements: dict[str, Requirement],
    graph: SkillGraph,
    *,
    remediation_skills: set[str] | None = None,
    include_capstone: bool = True,
) -> dict:
    """Generate a complete roadmap payload (phases + summary + gap report)."""
    remediation_skills = remediation_skills or set()
    expanded = expand_with_prerequisites(requirements, graph)
    proficiency = proficiency_map(db, learner.id, graph)
    rows = skill_rows(db, learner.id)
    confidence = {sid: row.confidence for sid, row in rows.items()}
    report = analyze_gaps(expanded, proficiency, graph, confidence)
    gaps = report.by_id()

    open_gaps = [item for item in report.items if item.status != "mastered" and item.gap > 0]
    skipped = [
        {"skill_id": i.skill_id, "name": i.name, "current": i.current, "reason": explain_skip(i)}
        for i in report.items
        if i.status == "mastered"
    ]

    if not open_gaps:
        return {
            "phases": [],
            "summary": _summary(learner, [], report, skipped),
            "report": report,
            "skipped": skipped,
        }

    # Ordering precedence, strongest first: prerequisite constraints (enforced
    # by the topological sort itself), curricular stage, prerequisite depth,
    # then gap priority. Depth before priority is what keeps a chapter reading
    # foundations-first instead of jumping to whatever scores highest.
    def sequence_priority(skill_id: str) -> float:
        item = gaps.get(skill_id)
        if item is None:
            return 0.0
        stage = CATEGORY_STAGE.get(item.category, DEFAULT_STAGE)
        return (10 - stage) * 1000.0 - graph.depth(skill_id) * 20.0 + item.priority / 100.0

    ordered_ids = graph.topological_order(
        {i.skill_id for i in open_gaps}, priority=sequence_priority
    )

    weekly_hours = max(1.0, float(learner.weekly_hours or 6.0))
    groups = _group_into_phases(
        [gaps[skill_id] for skill_id in ordered_ids], weekly_hours=weekly_hours
    )

    # ---- build each phase -------------------------------------------------
    assessable = _skills_with_questions(db)
    activities = {
        a.resource_id: a
        for a in db.scalars(select(Activity).where(Activity.learner_id == learner.id)).all()
    }
    used_resources: set[str] = set()
    phases: list[dict] = []
    cumulative_hours = 0.0
    goal_title = getattr(learner, "_goal_title", None) or "your goal"

    for index, group in enumerate(groups, start=1):
        group_skill_ids = [g.skill_id for g in group]

        # Remediation is an insertion, not just a ranking boost: when an
        # assessment exposes a weakness, targeted revision material is placed
        # at the front of the phase, ahead of anything new.
        resources: list[ScoredResource] = []
        for item in group:
            if item.skill_id not in remediation_skills:
                continue
            revision = score_resources(
                db,
                learner=learner,
                skill_ids=[item.skill_id],
                gaps=gaps,
                graph=graph,
                proficiency=proficiency,
                limit=1,
                remediation_skills=remediation_skills,
                remediation_only=True,
                exclude_resource_ids=used_resources,
            )
            resources.extend(revision)
            used_resources.update(r.resource_id for r in revision)

        for item in group:
            picked = score_resources(
                db,
                learner=learner,
                skill_ids=[item.skill_id],
                gaps=gaps,
                graph=graph,
                proficiency=proficiency,
                limit=RESOURCES_PER_SKILL,
                remediation_skills=remediation_skills,
                types=LEARNING_TYPES | {"practice"},
                exclude_resource_ids=used_resources,
            )
            resources.extend(picked)
            used_resources.update(p.resource_id for p in picked)

        practice = score_resources(
            db,
            learner=learner,
            skill_ids=group_skill_ids,
            gaps=gaps,
            graph=graph,
            proficiency=proficiency,
            limit=1,
            remediation_skills=remediation_skills,
            types={"practice"},
            exclude_resource_ids=used_resources,
        )
        used_resources.update(p.resource_id for p in practice)

        project = score_resources(
            db,
            learner=learner,
            skill_ids=group_skill_ids,
            gaps=gaps,
            graph=graph,
            proficiency=proficiency,
            limit=1,
            types={"project"},
            max_difficulty=CAPSTONE_DIFFICULTY - 1,
            exclude_resource_ids=used_resources,
        )
        used_resources.update(p.resource_id for p in project)

        # Assessment on the most important skill in the phase that we can test.
        assessment = None
        for item in sorted(group, key=lambda g: -g.priority):
            if item.skill_id in assessable:
                assessment = {"skill_id": item.skill_id, "skill_name": item.name}
                break

        hours = round(sum(_hours_needed(g) for g in group), 1)
        extra_minutes = sum(r.minutes for r in practice + project)
        hours = round(hours + extra_minutes / 60.0, 1)
        start_week = int(cumulative_hours // weekly_hours) + 1
        cumulative_hours += hours
        end_week = max(start_week, int((cumulative_hours - 0.01) // weekly_hours) + 1)

        phase = {
            "id": f"phase-{index}",
            "order": index,
            "title": _phase_title(group),
            "theme": CATEGORY_THEMES.get(group[0].category, group[0].category),
            "skills": [
                {
                    "skill_id": g.skill_id,
                    "name": g.name,
                    "category": g.category,
                    "current": g.current,
                    "target": g.target,
                    "gap": g.gap,
                    "status": g.status,
                    "priority": g.priority,
                    "hours": _hours_needed(g),
                    "is_revision": g.skill_id in remediation_skills,
                    "blockers": g.blockers,
                    "unlocks": g.unlocks[:4],
                }
                for g in group
            ],
            "resources": [r.to_dict() for r in resources],
            "practice": practice[0].to_dict() if practice else None,
            "project": project[0].to_dict() if project else None,
            "assessment": assessment,
            "milestone": _milestone(group, project[0] if project else None),
            "estimated_hours": hours,
            "start_week": start_week,
            "end_week": end_week,
            "is_revision": any(g.skill_id in remediation_skills for g in group),
        }
        phase["explanation"] = explain_phase(phase, goal_title)
        phases.append(phase)

    if include_capstone and len(phases) >= 3:
        capstone = _capstone_phase(
            db,
            learner=learner,
            gaps=gaps,
            graph=graph,
            proficiency=proficiency,
            requirement_ids=list(requirements.keys()),
            used_resources=used_resources,
            order=len(phases) + 1,
            weekly_hours=weekly_hours,
            cumulative_hours=cumulative_hours,
        )
        if capstone:
            cumulative_hours += capstone["estimated_hours"]
            phases.append(capstone)

    _apply_progress(phases, activities)

    return {
        "phases": phases,
        "summary": _summary(learner, phases, report, skipped),
        "report": report,
        "skipped": skipped,
    }


def _capstone_phase(
    db: Session,
    *,
    learner,
    gaps: dict[str, GapItem],
    graph: SkillGraph,
    proficiency: dict[str, float],
    requirement_ids: list[str],
    used_resources: set[str],
    order: int,
    weekly_hours: float,
    cumulative_hours: float,
) -> dict | None:
    picked = score_resources(
        db,
        learner=learner,
        skill_ids=requirement_ids,
        gaps=gaps,
        graph=graph,
        proficiency=proficiency,
        limit=1,
        types={"project"},
        exclude_resource_ids=used_resources,
    )
    if not picked:
        return None
    project = picked[0]
    hours = round(project.minutes / 60.0, 1)
    start_week = int(cumulative_hours // weekly_hours) + 1
    end_week = max(start_week, int((cumulative_hours + hours - 0.01) // weekly_hours) + 1)
    phase = {
        "id": f"phase-{order}",
        "order": order,
        "title": "Capstone",
        "theme": "Capstone",
        "skills": [],
        "resources": [],
        "practice": None,
        "project": project.to_dict(),
        "assessment": None,
        "milestone": f"Complete {project.title} and write it up as portfolio evidence.",
        "estimated_hours": hours,
        "start_week": start_week,
        "end_week": end_week,
        "is_revision": False,
    }
    phase["explanation"] = {
        "headline": "Capstone",
        "bullets": [
            "Combines the skills from every earlier phase into one deliverable.",
            "Portfolio evidence is what converts a roadmap into an interview conversation.",
        ],
        "source": "deterministic",
    }
    return phase


def _apply_progress(phases: list[dict], activities: dict[str, Activity]) -> None:
    """Mark phases completed/current/upcoming from real activity records."""
    first_open = True
    for phase in phases:
        resource_ids = [r["resource_id"] for r in phase["resources"]]
        for key in ("practice", "project"):
            if phase.get(key):
                resource_ids.append(phase[key]["resource_id"])
        total = len(resource_ids)
        done = sum(
            1
            for rid in resource_ids
            if rid in activities and activities[rid].status == "completed"
        )
        phase["total_items"] = total
        phase["completed_items"] = done
        phase["progress"] = round(100.0 * done / total, 1) if total else 0.0
        if total and done == total:
            phase["status"] = "completed"
        elif first_open:
            phase["status"] = "current"
            first_open = False
        else:
            phase["status"] = "upcoming"


def _summary(learner, phases: list[dict], report: GapReport, skipped: list[dict]) -> dict:
    total_hours = round(sum(p["estimated_hours"] for p in phases), 1)
    weekly_hours = max(1.0, float(learner.weekly_hours or 6.0))
    weeks = int(-(-total_hours // weekly_hours)) if total_hours else 0
    completion = date.today() + timedelta(weeks=weeks)
    skill_count = sum(len(p["skills"]) for p in phases)
    target_weeks = learner.target_weeks or weeks
    # If the plan overruns the learner's deadline, say what pace would meet it
    # rather than just flagging the miss.
    required_weekly_hours = (
        round(total_hours / target_weeks, 1) if target_weeks and weeks > target_weeks else None
    )
    return {
        "total_hours": total_hours,
        "total_weeks": weeks,
        "weekly_hours": weekly_hours,
        "phase_count": len(phases),
        "skill_count": skill_count,
        "estimated_completion": completion.isoformat(),
        "goal_coverage": report.goal_coverage,
        "skipped_count": len(skipped),
        "target_weeks": learner.target_weeks,
        "on_schedule": weeks <= target_weeks,
        "required_weekly_hours": required_weekly_hours,
    }


# ---------------------------------------------------------------------------
# Diffing: what changed between two roadmap versions, and why
# ---------------------------------------------------------------------------


def _skill_sequence(phases: list[dict]) -> list[str]:
    return [s["skill_id"] for p in phases for s in p.get("skills", [])]


def _all_resources(phases: list[dict]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for phase in phases:
        for resource in phase.get("resources", []):
            found[resource["resource_id"]] = resource
        for key in ("practice", "project"):
            item = phase.get(key)
            if item:
                found[item["resource_id"]] = item
    return found


def diff_paths(
    old_phases: list[dict], new_phases: list[dict], graph: SkillGraph
) -> list[dict]:
    """Human-readable change list between two roadmap versions."""
    old_seq = _skill_sequence(old_phases)
    new_seq = _skill_sequence(new_phases)
    old_set, new_set = set(old_seq), set(new_seq)
    changes: list[dict] = []

    for skill_id in new_seq:
        if skill_id not in old_set:
            changes.append(
                {
                    "kind": "added",
                    "skill_id": skill_id,
                    "name": graph.name(skill_id),
                    "detail": f"{graph.name(skill_id)} was added to your roadmap.",
                }
            )
    for skill_id in old_seq:
        if skill_id not in new_set:
            changes.append(
                {
                    "kind": "removed",
                    "skill_id": skill_id,
                    "name": graph.name(skill_id),
                    "detail": f"{graph.name(skill_id)} was removed - you no longer need it.",
                }
            )

    # Reordering, measured only over skills present in both versions.
    common_old = [s for s in old_seq if s in new_set]
    common_new = [s for s in new_seq if s in old_set]
    old_pos = {s: i for i, s in enumerate(common_old)}
    for new_index, skill_id in enumerate(common_new):
        previous = old_pos.get(skill_id)
        if previous is None or previous == new_index:
            continue
        if abs(previous - new_index) >= 2:
            direction = "earlier" if new_index < previous else "later"
            changes.append(
                {
                    "kind": "reordered",
                    "skill_id": skill_id,
                    "name": graph.name(skill_id),
                    "detail": f"{graph.name(skill_id)} moved {direction} in the sequence.",
                }
            )

    # Newly inserted revision material is the most meaningful resource-level
    # change to surface; routine reshuffles are left out to keep the list honest.
    old_resources = _all_resources(old_phases)
    for resource_id, resource in _all_resources(new_phases).items():
        if resource_id in old_resources or not resource.get("is_remediation"):
            continue
        changes.append(
            {
                "kind": "added",
                "skill_id": resource.get("primary_skill_id"),
                "name": resource.get("primary_skill_name"),
                "detail": (
                    f'Inserted "{resource["title"]}" as targeted revision for '
                    f'{resource["primary_skill_name"]}.'
                ),
            }
        )

    if len(old_phases) != len(new_phases):
        changes.append(
            {
                "kind": "restructured",
                "skill_id": None,
                "name": None,
                "detail": f"Roadmap resized from {len(old_phases)} to {len(new_phases)} phases.",
            }
        )
    return changes


# ---------------------------------------------------------------------------
# Next best action
# ---------------------------------------------------------------------------


def next_best_action(db: Session, learner, phases: list[dict], report: GapReport) -> dict | None:
    """The single most useful thing to do right now, with its justification."""
    activities = {
        a.resource_id: a
        for a in db.scalars(select(Activity).where(Activity.learner_id == learner.id)).all()
    }

    for phase in phases:
        if phase.get("status") == "completed":
            continue
        candidates: list[dict] = []
        candidates.extend(phase.get("resources", []))
        if phase.get("practice"):
            candidates.append(phase["practice"])
        if phase.get("project"):
            candidates.append(phase["project"])

        # Prefer something already started, then the highest-scoring unstarted item.
        in_progress = [
            c
            for c in candidates
            if c["resource_id"] in activities
            and activities[c["resource_id"]].status == "in_progress"
        ]
        pool = in_progress or [
            c
            for c in candidates
            if c["resource_id"] not in activities
            or activities[c["resource_id"]].status == "not_started"
        ]
        if not pool:
            continue
        best = max(pool, key=lambda c: c.get("score", 0))
        gap = report.by_id().get(best["primary_skill_id"])
        blocker_note = None
        if gap and gap.blockers:
            blocker_note = (
                "Strengthen " + ", ".join(b["name"] for b in gap.blockers) + " alongside this."
            )
        return {
            "resource_id": best["resource_id"],
            "title": best["title"],
            "type": best["type"],
            "provider": best["provider"],
            "url": best.get("url", ""),
            "provenance": best.get("provenance", "curated_public"),
            "minutes": best["minutes"],
            "skill_id": best["primary_skill_id"],
            "skill_name": best["primary_skill_name"],
            "phase_title": phase["title"],
            "phase_id": phase["id"],
            "reasons": best.get("reasons", []),
            "blocker_note": blocker_note,
            "status": activities[best["resource_id"]].status
            if best["resource_id"] in activities
            else "not_started",
        }

    # Everything in the roadmap is done - suggest an assessment to confirm.
    for phase in phases:
        if phase.get("assessment"):
            return {
                "resource_id": None,
                "title": f"Assessment: {phase['assessment']['skill_name']}",
                "type": "assessment",
                "provider": "LearnPath",
                "url": "",
                "provenance": "platform",
                "minutes": 10,
                "skill_id": phase["assessment"]["skill_id"],
                "skill_name": phase["assessment"]["skill_name"],
                "phase_title": phase["title"],
                "phase_id": phase["id"],
                "reasons": ["Your roadmap is complete - verify your level before moving on."],
                "blocker_note": None,
                "status": "not_started",
            }
    return None
