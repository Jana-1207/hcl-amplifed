"""Natural-language understanding for onboarding.

Two implementations of the same contract:

* ``extract_with_llm``  - semantic extraction, grounded by passing the real
  skill and role vocabulary into the prompt so the model maps onto catalog ids
  rather than inventing its own taxonomy.
* ``extract_heuristic`` - clause-level keyword extraction with negation
  handling. Always available, and used whenever the LLM is unset, slow or
  returns something that fails validation.

Both return an ``ExtractedProfile``; everything downstream is identical.
"""

from __future__ import annotations

import logging
import re

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Role
from ..engine.skill_graph import SkillGraph
from .llm import LLMCallInfo, get_llm

logger = logging.getLogger(__name__)

VALID_LEVELS = {"beginner", "intermediate", "advanced"}
VALID_FORMATS = {"video", "reading", "interactive", "project", "mixed"}

# Words that flip a clause from "I know this" to "this is a gap".
NEGATION_MARKERS = (
    "haven't", "have not", "havent", "no experience", "not worked", "never",
    "don't know", "dont know", "do not know", "not familiar", "unfamiliar",
    "want to learn", "need to learn", "would like to learn", "hoping to learn",
    "struggle", "struggling", "weak", "no exposure", "zero experience",
    "not confident", "little experience", "new to",
)

PROFICIENCY_MARKERS = (
    (("expert", "expert-level", "mastered", "years of"), 88),
    (("advanced", "strong", "very comfortable", "deep experience", "professionally"), 82),
    (("solid", "confident", "comfortable", "good at", "experienced", "well", "proficient"), 70),
    (("decent", "working knowledge", "used", "familiar"), 58),
    (("some", "a bit of", "a little", "learning", "beginner", "basic", "basics", "intro"), 38),
)

INTEREST_KEYWORDS = {
    "healthcare": "Healthcare",
    "finance": "Finance",
    "fintech": "Finance",
    "robotics": "Robotics",
    "computer vision": "Computer Vision",
    "vision": "Computer Vision",
    "nlp": "Language & Text",
    "language": "Language & Text",
    "chatbot": "Conversational AI",
    "agent": "AI Agents",
    "recommendation": "Recommender Systems",
    "research": "Research",
    "startup": "Startups",
    "product": "Product Engineering",
    "education": "Education",
}

FORMAT_KEYWORDS = {
    "video": ("video", "videos", "watch", "youtube", "lecture", "lectures"),
    "reading": ("read", "reading", "book", "books", "article", "articles", "docs", "documentation"),
    "interactive": ("interactive", "hands-on", "hands on", "exercises", "practice", "notebook"),
    "project": ("project", "projects", "build", "building", "portfolio", "ship"),
}


class ExtractedSkill(BaseModel):
    name: str = Field(description="Skill name exactly as it appears in the provided skill list")
    proficiency: int = Field(description="0-100 estimate of the learner's current level")
    stated: bool = Field(description="True if the learner claimed it, false if they said it is a gap")


class ExtractedProfile(BaseModel):
    name: str = Field(description="Learner's first name, or an empty string if not given")
    goal_summary: str = Field(description="One sentence restating the learner's goal")
    target_role: str = Field(description="Role title from the provided role list, or empty string")
    experience_level: str = Field(description="One of: beginner, intermediate, advanced")
    skills: list[ExtractedSkill] = Field(description="Skills mentioned, known or explicitly missing")
    interests: list[str] = Field(description="Domains or topics the learner cares about")
    preferred_formats: list[str] = Field(
        description="Any of: video, reading, interactive, project"
    )
    weekly_hours: float = Field(description="Hours per week available, 0 if not stated")
    target_weeks: int = Field(description="Target timeline in weeks, 0 if not stated")
    follow_up_question: str = Field(
        description="One short question to ask next, or empty string if nothing is missing"
    )


SYSTEM_PROMPT = """You extract structured learner profiles for a learning-path platform.

Rules:
- Map skills and roles ONLY onto the vocabularies provided in the user message. Never invent names.
- When the learner says they do NOT know something ("I haven't worked with deep learning"),
  still include it with stated=false and a low proficiency. That is a gap signal, not noise.
- proficiency is your calibrated estimate of their current level from 0-100:
  basic/some = 30-45, comfortable/solid = 55-70, strong/advanced = 75-90.
- experience_level must be exactly one of: beginner, intermediate, advanced.
- preferred_formats entries must be from: video, reading, interactive, project.
- If hours per week or a timeline were not stated, return 0 for those fields.
- follow_up_question should ask for the single most useful missing detail, in one short sentence.
"""


# ---------------------------------------------------------------------------
# Deterministic extraction
# ---------------------------------------------------------------------------


def _split_clauses(text: str) -> list[str]:
    """Split on clause boundaries only - never on commas.

    Negation is clause-scoped: in "I haven't worked with deep learning, LLMs or
    RAG" the comma-separated items are a *list* governed by one "haven't". If
    commas split the clause, every item after the first would be read as a
    claim of knowledge, which is exactly backwards.
    """
    parts = re.split(r"[.;!?\n]|\bbut\b|\bhowever\b|\balthough\b|\bthough\b", text, flags=re.I)
    return [p.strip() for p in parts if p and p.strip()]


def _is_negated(clause: str) -> bool:
    lowered = clause.lower()
    return any(marker in lowered for marker in NEGATION_MARKERS)


def _first_marker(text: str) -> int | None:
    for markers, value in PROFICIENCY_MARKERS:
        if any(marker in text for marker in markers):
            return value
    return None


def _proficiency_for(clause: str, position: int, length: int, default: int = 55) -> int:
    """Score a single skill mention from the qualifier that governs it.

    Qualifiers attach either side of the noun, so both are checked:

        "I know Python well and basic machine learning"
                       ^^^^ trailing, applies to Python
                              ^^^^^ leading, applies to machine learning

    The trailing window stops at the next conjunction so a later item's
    qualifier cannot leak backwards onto this one.
    """
    if position < 0:
        position = 0
    suffix = clause[position + length :].lower()
    boundary = re.search(r"\b(?:and|or|with|plus)\b|[,;]", suffix)
    trailing = suffix[: boundary.start()] if boundary else suffix
    value = _first_marker(trailing)
    if value is not None:
        return value

    prefix = clause[:position].lower()
    best_index, best_value = -1, default
    for markers, marker_value in PROFICIENCY_MARKERS:
        for marker in markers:
            index = prefix.rfind(marker)
            if index > best_index:
                best_index, best_value = index, marker_value
    return best_value if best_index >= 0 else default


def _parse_hours(text: str) -> float:
    lowered = text.lower()
    patterns = [
        r"(\d+(?:\.\d+)?)\s*(?:\+)?\s*(?:hours?|hrs?)\s*(?:a|per|/|each)\s*week",
        r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\s*weekly",
        r"(\d+(?:\.\d+)?)\s*h\s*/\s*w",
    ]
    for pattern in patterns:
        match = re.search(pattern, lowered)
        if match:
            return float(match.group(1))
    if "weekend" in lowered:
        return 8.0
    if "full time" in lowered or "full-time" in lowered:
        return 35.0
    return 0.0


def _parse_timeline(text: str) -> int:
    lowered = text.lower()
    match = re.search(r"(\d+)\s*(month|months)", lowered)
    if match:
        return int(match.group(1)) * 4
    match = re.search(r"(\d+)\s*(week|weeks)", lowered)
    if match:
        return int(match.group(1))
    match = re.search(r"(\d+)\s*(year|years)", lowered)
    if match:
        return int(match.group(1)) * 52
    return 0


def _parse_level(text: str, skills: list[ExtractedSkill]) -> str:
    lowered = text.lower()
    if any(w in lowered for w in ("complete beginner", "brand new", "just starting", "no background")):
        return "beginner"
    if any(w in lowered for w in ("senior", "lead", "years of experience", "professionally", "advanced")):
        return "advanced"
    known = [s.proficiency for s in skills if s.stated]
    if not known:
        return "beginner"
    average = sum(known) / len(known)
    if average >= 75:
        return "advanced"
    if average >= 40:
        return "intermediate"
    return "beginner"


def _parse_formats(text: str) -> list[str]:
    lowered = text.lower()
    found = [fmt for fmt, keywords in FORMAT_KEYWORDS.items() if any(k in lowered for k in keywords)]
    return found


def _parse_interests(text: str) -> list[str]:
    lowered = text.lower()
    seen: list[str] = []
    for keyword, label in INTEREST_KEYWORDS.items():
        if keyword in lowered and label not in seen:
            seen.append(label)
    return seen[:4]


def _match_role(db: Session, text: str) -> str:
    lowered = text.lower()
    best: tuple[int, str] = (0, "")
    for role in db.scalars(select(Role)).all():
        candidates = [role.title.lower()] + [a.lower() for a in (role.aliases or [])]
        for candidate in candidates:
            if candidate in lowered and len(candidate) > best[0]:
                best = (len(candidate), role.title)
    return best[1]


def extract_heuristic(db: Session, graph: SkillGraph, text: str) -> ExtractedProfile:
    """Clause-level keyword extraction. Always works, no network required."""
    skills: dict[str, ExtractedSkill] = {}

    for clause in _split_clauses(text):
        negated = _is_negated(clause)
        matches = graph.match_terms([clause])
        # match_terms works on whole strings; also try individual noun-ish chunks
        # so "Python and basic machine learning" yields both skills separately.
        for chunk in re.split(r"\b(?:and|or|plus|as well as)\b", clause, flags=re.I):
            matches.update(graph.match_terms([chunk.strip()]))
        lowered_clause = clause.lower()
        for skill_id, term in matches.items():
            node = graph.get(skill_id)
            if node is None:
                continue
            position = lowered_clause.find(term.lower())
            proficiency = (
                5 if negated else _proficiency_for(clause, position, len(term))
            )
            existing = skills.get(node.name)
            if existing is None or (not negated and proficiency > existing.proficiency):
                skills[node.name] = ExtractedSkill(
                    name=node.name, proficiency=proficiency, stated=not negated
                )

    skill_list = list(skills.values())
    name_match = re.search(r"(?:[Ii]'?m|[Ii] am|[Mm]y name is)\s+([A-Z][a-z]{1,20})\b", text)
    return ExtractedProfile(
        name=name_match.group(1) if name_match else "",
        goal_summary=_goal_summary(text),
        target_role=_match_role(db, text),
        experience_level=_parse_level(text, skill_list),
        skills=skill_list,
        interests=_parse_interests(text),
        preferred_formats=_parse_formats(text),
        weekly_hours=_parse_hours(text),
        target_weeks=_parse_timeline(text),
        follow_up_question="",
    )


def _goal_summary(text: str) -> str:
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        lowered = sentence.lower()
        if any(w in lowered for w in ("want", "goal", "become", "aiming", "looking to", "transition")):
            return sentence.strip()
    return text.strip().split("\n")[0][:200]


# ---------------------------------------------------------------------------
# LLM extraction
# ---------------------------------------------------------------------------


def _vocabulary(db: Session, graph: SkillGraph) -> str:
    skill_names = sorted(node.name for node in graph.nodes.values())
    role_titles = sorted(r.title for r in db.scalars(select(Role)).all())
    return (
        "SKILL VOCABULARY (use these exact names):\n"
        + "\n".join(f"- {n}" for n in skill_names)
        + "\n\nROLE VOCABULARY (use one of these exact titles):\n"
        + "\n".join(f"- {t}" for t in role_titles)
    )


def extract_profile(
    db: Session, graph: SkillGraph, text: str
) -> tuple[ExtractedProfile, LLMCallInfo]:
    """Extract a profile, preferring the LLM and falling back deterministically."""
    llm = get_llm()
    fallback = extract_heuristic(db, graph, text)

    if not llm.available or not text.strip():
        return fallback, LLMCallInfo(used_llm=False)

    # The catalog vocabulary is identical for every learner, so it belongs in
    # the system message: that keeps the prompt prefix stable and cacheable,
    # leaving only the transcript in the variable half.
    system = f"{SYSTEM_PROMPT}\n{_vocabulary(db, graph)}"
    parsed, info = llm.parse_json(
        schema_model=ExtractedProfile,
        system=system,
        user=f"LEARNER MESSAGES:\n{text.strip()}",
        cache_scope="profile_extraction",
        max_tokens=2000,
    )
    if parsed is None:
        return fallback, info

    parsed = _sanitise(parsed, fallback)
    return parsed, info


def _sanitise(parsed: ExtractedProfile, fallback: ExtractedProfile) -> ExtractedProfile:
    """Clamp LLM output into valid ranges and backfill anything it missed."""
    if parsed.experience_level not in VALID_LEVELS:
        parsed.experience_level = fallback.experience_level
    parsed.preferred_formats = [f for f in parsed.preferred_formats if f in VALID_FORMATS]
    if not parsed.preferred_formats:
        parsed.preferred_formats = fallback.preferred_formats
    parsed.skills = [
        ExtractedSkill(
            name=s.name,
            proficiency=max(0, min(100, int(s.proficiency))),
            stated=bool(s.stated),
        )
        for s in parsed.skills
        if s.name.strip()
    ]
    if not parsed.skills:
        parsed.skills = fallback.skills
    if parsed.weekly_hours <= 0:
        parsed.weekly_hours = fallback.weekly_hours
    if parsed.target_weeks <= 0:
        parsed.target_weeks = fallback.target_weeks
    if not parsed.goal_summary.strip():
        parsed.goal_summary = fallback.goal_summary
    if not parsed.target_role.strip():
        parsed.target_role = fallback.target_role
    if not parsed.name.strip():
        parsed.name = fallback.name
    parsed.interests = parsed.interests[:6] or fallback.interests
    return parsed


# ---------------------------------------------------------------------------
# Resolution onto catalog ids
# ---------------------------------------------------------------------------


def resolve_role_id(db: Session, title: str) -> str | None:
    if not title:
        return None
    lowered = title.strip().lower()
    for role in db.scalars(select(Role)).all():
        if role.title.lower() == lowered:
            return role.id
        if lowered in [a.lower() for a in (role.aliases or [])]:
            return role.id
    for role in db.scalars(select(Role)).all():
        candidates = [role.title.lower()] + [a.lower() for a in (role.aliases or [])]
        if any(c in lowered or lowered in c for c in candidates):
            return role.id
    return None


def resolve_skills(graph: SkillGraph, skills: list[ExtractedSkill]) -> dict[str, dict]:
    """Map extracted skill names onto catalog skill ids."""
    resolved: dict[str, dict] = {}
    by_name = {node.name.lower(): node.id for node in graph.nodes.values()}
    for entry in skills:
        skill_id = by_name.get(entry.name.strip().lower())
        if skill_id is None:
            matches = graph.match_terms([entry.name])
            skill_id = next(iter(matches), None)
        if skill_id is None:
            continue
        current = resolved.get(skill_id)
        if current is None or entry.proficiency > current["proficiency"]:
            resolved[skill_id] = {
                "proficiency": max(0, min(100, entry.proficiency)),
                "stated": entry.stated,
                "label": entry.name,
            }
    return resolved


def missing_fields(profile: ExtractedProfile, role_id: str | None) -> list[str]:
    missing: list[str] = []
    if not role_id:
        missing.append("goal")
    if profile.weekly_hours <= 0:
        missing.append("weekly_hours")
    if not profile.skills:
        missing.append("skills")
    return missing
