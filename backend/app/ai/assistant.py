"""The learning assistant.

The assistant is not a free-floating chatbot: it is given the learner's actual
profile, gaps and roadmap, and it can only act through a small, validated
action space. The LLM proposes an action; the server validates it against the
catalog and executes it through the same adaptation pipeline the UI uses, so a
conversation can genuinely reshape the roadmap without the model ever writing
to the database directly.

Without an API key the same intents are detected with keyword rules and the
answers are composed from the learner's real data, so the feature still works.
"""

from __future__ import annotations

import logging
import re

from pydantic import BaseModel, Field

from ..engine.explain import explain_skill
from ..engine.gap_analysis import GapReport
from ..engine.skill_graph import SkillGraph
from .llm import LLMCallInfo, get_llm

logger = logging.getLogger(__name__)

ACTION_KINDS = {
    "none",
    "mark_known",
    "too_easy",
    "too_hard",
    "change_availability",
    "start_assessment",
}


class AssistantAction(BaseModel):
    kind: str = Field(
        description=(
            "One of: none, mark_known, too_easy, too_hard, change_availability, start_assessment"
        )
    )
    skill_name: str = Field(description="Exact skill name from the roadmap context, or empty string")
    value: float = Field(
        description="Proficiency 0-100 for mark_known, hours per week for change_availability, else 0"
    )


class AssistantReply(BaseModel):
    reply: str = Field(description="Answer to the learner, 2-5 sentences, plain text")
    action: AssistantAction = Field(description="The plan change this message requests, if any")


SYSTEM_PROMPT = """You are the learning coach inside a personalised learning-path product.

You are given the learner's real profile, skill gaps and roadmap as JSON. Answer using only
that data - never invent skills, scores, resources or timelines.

You may request exactly one plan change per message, using the action field:
- mark_known: the learner says they already know a skill (set value to a proficiency 0-100)
- too_easy / too_hard: the learner says the current material is mispitched
- change_availability: the learner states new hours per week (set value to the hours)
- start_assessment: the learner wants to be tested, or you need evidence before shortening the plan
- none: the message is a question, not a request to change the plan

skill_name must be copied exactly from the roadmap context. If no skill matches, use an empty
string and kind "none".

Style: direct and concrete. Cite the learner's actual numbers (current %, target %, phase names).
Do not use markdown headings or bullet lists longer than three items. Never apologise for being an AI.
"""


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------


def build_context(
    *,
    learner,
    goal_title: str,
    report: GapReport,
    phases: list[dict],
    summary: dict,
    next_action: dict | None,
) -> dict:
    """Compact, LLM-friendly view of the learner's real state."""
    current_phase = next((p for p in phases if p.get("status") == "current"), None)
    return {
        "learner": {
            "name": learner.name,
            "goal": goal_title,
            "goal_statement": learner.goal_summary or learner.goal_text,
            "experience_level": learner.experience_level,
            "weekly_hours": learner.weekly_hours,
            "target_weeks": learner.target_weeks,
            "preferred_formats": (learner.preferences or {}).get("formats", []),
        },
        "progress": {
            "goal_coverage_pct": report.goal_coverage,
            "total_weeks": summary.get("total_weeks"),
            "estimated_completion": summary.get("estimated_completion"),
            "phase_count": len(phases),
        },
        "top_gaps": [
            {
                "skill": item.name,
                "current": item.current,
                "target": item.target,
                "status": item.status,
                "blocked_by": [b["name"] for b in item.blockers],
                "unlocks": item.unlocks[:3],
            }
            for item in report.priority_gaps
        ],
        "already_meets_target": [
            item.name for item in report.items if item.status == "mastered"
        ][:12],
        "current_phase": (
            {
                "title": current_phase["title"],
                "skills": [s["name"] for s in current_phase.get("skills", [])],
                "resources": [r["title"] for r in current_phase.get("resources", [])[:4]],
                "milestone": current_phase.get("milestone"),
            }
            if current_phase
            else None
        ),
        "upcoming_phases": [
            {"title": p["title"], "skills": [s["name"] for s in p.get("skills", [])]}
            for p in phases
            if p.get("status") == "upcoming"
        ][:5],
        "next_action": (
            {
                "title": next_action["title"],
                "minutes": next_action["minutes"],
                "skill": next_action["skill_name"],
                "why": next_action.get("reasons", []),
            }
            if next_action
            else None
        ),
    }


# ---------------------------------------------------------------------------
# Deterministic intent handling
# ---------------------------------------------------------------------------


def _find_skill(message: str, graph: SkillGraph, phases: list[dict]) -> str | None:
    """Prefer skills that are actually on this learner's roadmap."""
    roadmap_ids = [s["skill_id"] for p in phases for s in p.get("skills", [])]
    matches = graph.match_terms([message])
    for skill_id in roadmap_ids:
        if skill_id in matches:
            return skill_id
    return next(iter(matches), None)


def detect_intent(
    message: str, graph: SkillGraph, phases: list[dict]
) -> tuple[str, str | None, float]:
    lowered = message.lower().strip()
    skill_id = _find_skill(message, graph, phases)

    hours = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)", lowered)
    if hours and any(w in lowered for w in ("week", "only have", "just have", "can spend", "available")):
        return "change_availability", None, float(hours.group(1))

    if any(
        p in lowered
        for p in ("already know", "i know", "familiar with", "done this", "worked with", "skip")
    ) and skill_id:
        if "skip" in lowered and not any(p in lowered for p in ("already know", "i know")):
            return "explain_skip", skill_id, 0.0
        return "mark_known", skill_id, 80.0

    if any(p in lowered for p in ("too easy", "boring", "trivial", "harder", "more advanced")):
        return "too_easy", skill_id, 0.0
    if any(p in lowered for p in ("too hard", "too difficult", "struggling", "lost", "confused", "easier")):
        return "too_hard", skill_id, 0.0
    if any(p in lowered for p in ("test me", "assess", "quiz", "check my level")):
        return "start_assessment", skill_id, 0.0
    if lowered.startswith("why") or "why am i" in lowered or "why do i" in lowered:
        return "explain_why", skill_id, 0.0
    if any(p in lowered for p in ("what next", "what should i do", "next step", "what now")):
        return "next_action", None, 0.0
    if any(p in lowered for p in ("how am i doing", "my progress", "how far", "on track")):
        return "progress", None, 0.0
    if lowered.startswith("explain") or "what is" in lowered or "tell me about" in lowered:
        return "explain_topic", skill_id, 0.0
    return "unknown", skill_id, 0.0


def deterministic_reply(
    *,
    intent: str,
    skill_id: str | None,
    value: float,
    graph: SkillGraph,
    report: GapReport,
    phases: list[dict],
    context: dict,
    goal_title: str,
    proficiency: dict[str, float],
) -> str:
    gaps = report.by_id()
    name = graph.name(skill_id) if skill_id else None

    if intent == "next_action":
        action = context.get("next_action")
        if not action:
            return "Your roadmap is complete. Take an assessment on any phase skill to confirm your level."
        why = " ".join(action.get("why", [])[:2])
        return (
            f"Next up: {action['title']} (~{action['minutes']} minutes), targeting {action['skill']}. {why}"
        ).strip()

    if intent == "progress":
        completed = [p["title"] for p in phases if p.get("status") == "completed"]
        current = next((p["title"] for p in phases if p.get("status") == "current"), "not started")
        return (
            f"You are at {report.goal_coverage:.0f}% of what {goal_title} requires. "
            f"{len(completed)} of {len(phases)} phases complete, currently in {current}. "
            f"Estimated finish: {context['progress'].get('estimated_completion')}."
        )

    if intent in {"explain_why", "explain_skip"} and skill_id and skill_id in gaps:
        explanation = explain_skill(gaps[skill_id], graph, goal_title, proficiency)
        bullets = " ".join(explanation["bullets"])
        if intent == "explain_skip":
            gap = gaps[skill_id]
            if gap.unlock_count:
                return (
                    f"You can skip {name} only if you already know it - {gap.unlock_count} later "
                    f"skills depend on it ({', '.join(gap.unlocks[:3])}). {bullets} "
                    f"If you do know it, say so and I will remove it, or take a short assessment to confirm."
                )
            return f"{name} has nothing downstream depending on it, so skipping is low risk. {bullets}"
        return bullets

    if intent == "explain_topic" and skill_id:
        node = graph.get(skill_id)
        if node:
            gap = gaps.get(skill_id)
            position = ""
            if gap:
                position = (
                    f" You are at {int(gap.current)}% against a {int(gap.target)}% target for {goal_title}."
                )
            return f"{node.name}: {node.description} Key topics: {', '.join(node.topics[:4])}.{position}"

    if intent == "mark_known" and name:
        return f"Noted - marking {name} as already known and rebuilding your roadmap around it."
    if intent == "too_easy" and name:
        return f"Raising the difficulty on {name} and skipping the introductory material."
    if intent == "too_hard" and name:
        return f"Adding revision and easier material for {name} before the parts that build on it."
    if intent == "change_availability" and value:
        return f"Rescheduling your roadmap for {value:g} hours per week."
    if intent == "start_assessment" and name:
        return f"Starting a short adaptive assessment on {name} to measure where you actually are."

    # Unknown intent: answer with the most useful thing we know.
    top = report.priority_gaps[0] if report.priority_gaps else None
    if top:
        return (
            f"Your biggest open gap for {goal_title} is {top.name} "
            f"({int(top.current)}% against a {int(top.target)}% target). "
            "Ask me why something is on your roadmap, tell me if a topic is too easy or too hard, "
            "or say what you already know and I will adapt the plan."
        )
    return "Ask me why something is on your roadmap, or tell me what you already know and I will adapt the plan."


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _resolve_action(
    action: AssistantAction, graph: SkillGraph, phases: list[dict]
) -> tuple[str, str | None, float]:
    kind = action.kind if action.kind in ACTION_KINDS else "none"
    skill_id = None
    if action.skill_name.strip():
        by_name = {node.name.lower(): node.id for node in graph.nodes.values()}
        skill_id = by_name.get(action.skill_name.strip().lower())
        if skill_id is None:
            skill_id = _find_skill(action.skill_name, graph, phases)
    value = float(action.value or 0.0)
    if kind in {"mark_known", "too_easy", "too_hard", "start_assessment"} and skill_id is None:
        kind = "none"
    if kind == "change_availability" and value <= 0:
        kind = "none"
    return kind, skill_id, value


def respond(
    *,
    message: str,
    history: list[dict],
    context: dict,
    graph: SkillGraph,
    report: GapReport,
    phases: list[dict],
    goal_title: str,
    proficiency: dict[str, float],
) -> tuple[str, str, str | None, float, LLMCallInfo]:
    """Return (reply_text, action_kind, skill_id, value, call_info)."""
    intent, skill_id, value = detect_intent(message, graph, phases)
    fallback_kind = intent if intent in ACTION_KINDS else "none"
    fallback_text = deterministic_reply(
        intent=intent,
        skill_id=skill_id,
        value=value,
        graph=graph,
        report=report,
        phases=phases,
        context=context,
        goal_title=goal_title,
        proficiency=proficiency,
    )

    llm = get_llm()
    if not llm.available:
        return fallback_text, fallback_kind, skill_id, value, LLMCallInfo(used_llm=False)

    import json

    transcript = "\n".join(
        f"{m['role'].upper()}: {m['content']}" for m in history[-6:]
    )
    user = (
        f"LEARNER CONTEXT (JSON):\n{json.dumps(context, indent=2)}\n\n"
        f"RECENT CONVERSATION:\n{transcript or '(none)'}\n\n"
        f"LEARNER MESSAGE:\n{message.strip()}"
    )
    parsed, info = llm.parse_json(
        schema_model=AssistantReply,
        system=SYSTEM_PROMPT,
        user=user,
        cache_scope="assistant",
        max_tokens=1500,
        effort="low",
    )
    if parsed is None or not parsed.reply.strip():
        return fallback_text, fallback_kind, skill_id, value, info

    kind, resolved_skill, resolved_value = _resolve_action(parsed.action, graph, phases)
    if kind == "none" and fallback_kind != "none":
        # The rules spotted an actionable request the model treated as chat.
        kind, resolved_skill, resolved_value = fallback_kind, skill_id, value
    return parsed.reply.strip(), kind, resolved_skill, resolved_value, info
