"""Explanation builders.

Every string produced here is derived from data the system actually holds -
gap sizes, prerequisite edges, role importance weights, assessment evidence.
Nothing is invented. The LLM layer may rewrite these bullets into smoother
prose, but the facts always originate from this module.
"""

from __future__ import annotations

from .gap_analysis import GapItem
from .skill_graph import SkillGraph


def explain_skill(
    gap: GapItem,
    graph: SkillGraph,
    goal_title: str,
    proficiency: dict[str, float],
) -> dict:
    """Answer "why am I learning this, now?" for a single skill."""
    bullets: list[str] = []

    if gap.importance >= 0.85:
        bullets.append(f"{gap.name} is a core requirement for {goal_title} (importance {gap.importance:.2f}).")
    elif gap.origin == "prerequisite":
        dependents = [
            graph.name(d) for d in graph.dependents.get(gap.skill_id, [])
        ][:3]
        if dependents:
            bullets.append(
                f"{gap.name} is not itself on the {goal_title} list, but "
                f"{', '.join(dependents)} depend on it."
            )
        else:
            bullets.append(f"{gap.name} is a prerequisite inside your roadmap.")
    else:
        bullets.append(f"{goal_title} expects {int(gap.target)}% proficiency in {gap.name}.")

    if gap.status == "missing":
        bullets.append(f"Your profile shows no evidence yet in {gap.name}, against a target of {int(gap.target)}%.")
    elif gap.status == "weak":
        bullets.append(
            f"You are at {int(gap.current)}% against a {int(gap.target)}% target - a {int(gap.gap)}-point gap."
        )
    elif gap.status == "on_track":
        bullets.append(
            f"You are close at {int(gap.current)}%; this closes the last {int(gap.gap)} points."
        )
    else:
        bullets.append(f"You already meet the {int(gap.target)}% target at {int(gap.current)}%.")

    if gap.blockers:
        names = ", ".join(b["name"] for b in gap.blockers)
        bullets.append(f"Blocked until you strengthen: {names}.")
    else:
        prereqs = graph.prereqs_of(gap.skill_id)
        if prereqs:
            satisfied = ", ".join(graph.name(p) for p in prereqs[:3])
            bullets.append(f"You already satisfy the prerequisites ({satisfied}).")

    if gap.unlock_count:
        unlocked = ", ".join(gap.unlocks[:3])
        more = f" and {gap.unlock_count - 3} more" if gap.unlock_count > 3 else ""
        bullets.append(f"Learning it unlocks {unlocked}{more} later in your roadmap.")

    if gap.confidence < 0.5 and gap.current > 0:
        bullets.append(
            "This estimate comes from your self-report only - an assessment would sharpen it."
        )

    return {
        "headline": f"Why {gap.name} now?",
        "bullets": bullets,
        "source": "deterministic",
    }


def explain_phase(phase: dict, goal_title: str) -> dict:
    skill_names = [s["name"] for s in phase.get("skills", [])]
    bullets = [
        f"Covers {', '.join(skill_names)} - the next prerequisite-ready block toward {goal_title}.",
    ]
    hours = phase.get("estimated_hours")
    if hours:
        bullets.append(
            f"About {int(hours)} hours of work, roughly weeks {phase.get('start_week')}-{phase.get('end_week')} at your current pace."
        )
    if phase.get("project"):
        bullets.append(f"Applied through: {phase['project']['title']}.")
    if phase.get("assessment"):
        bullets.append(
            f"Closes with an assessment on {phase['assessment']['skill_name']} so the roadmap can adapt to what you actually retained."
        )
    return {"headline": phase.get("title", "Phase"), "bullets": bullets, "source": "deterministic"}


def explain_skip(gap: GapItem) -> str:
    return (
        f"{gap.name}: already at {int(gap.current)}% against a {int(gap.target)}% target - "
        "removed from the roadmap so you are not taught what you can already do."
    )


def explain_assessment(result: dict, skill_name: str) -> list[str]:
    bullets = [
        f"Scored {int(result['score'])}% across {result['question_count']} adaptive questions on {skill_name}.",
        f"Estimated proficiency updated to {int(result['estimated_proficiency'])}%.",
    ]
    if result.get("weak_topics"):
        bullets.append("Weak areas detected: " + ", ".join(result["weak_topics"]) + ".")
    if result.get("strong_topics"):
        bullets.append("Solid areas: " + ", ".join(result["strong_topics"]) + ".")
    return bullets
