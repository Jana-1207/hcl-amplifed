"""Job description parsing.

Turns a pasted job ad into a requirement set expressed in catalog skill ids,
so the same gap engine that handles roles can handle "this specific job".

The LLM is used for semantic reading (it recognises that "experience shipping
LLM features to production" implies RAG and deployment). The catalog remains
authoritative: anything the model returns is matched back onto real skill ids,
and terms that do not match are reported as unmatched rather than silently
dropped.
"""

from __future__ import annotations

import logging
import re

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..engine.skill_graph import SkillGraph
from .llm import LLMCallInfo, get_llm

logger = logging.getLogger(__name__)

MUST_HAVE_MARKERS = ("required", "must have", "must-have", "essential", "you have", "requirements")
NICE_MARKERS = ("nice to have", "nice-to-have", "preferred", "bonus", "plus", "desirable", "optional")

# Technologies that show up in postings but that this catalog does not teach or
# assess. Reporting them explicitly is more honest than silently dropping them,
# and it tells the learner what the roadmap is *not* covering.
UNSUPPORTED_TERMS = (
    "kubernetes", "terraform", "ansible", "jenkins", "kafka", "snowflake", "databricks",
    "hadoop", "scala", "java", "c++", "golang", "rust", "ruby", "php", "typescript",
    "javascript", "react", "angular", "vue", "tableau", "power bi", "looker", "excel",
    "salesforce", "sap", "matlab", "julia", "elasticsearch", "redis", "graphql",
    "grafana", "prometheus", "datadog", "jira", "figma",
)


class JobSkill(BaseModel):
    name: str = Field(description="Skill name from the provided vocabulary")
    importance: float = Field(description="0.4 for nice-to-have, 0.7 for expected, 1.0 for must-have")
    evidence: str = Field(description="Short quote or phrase from the posting that implies this skill")


class ParsedJob(BaseModel):
    title: str = Field(description="Job title, or an empty string")
    company: str = Field(description="Company name, or an empty string")
    seniority: str = Field(description="One of: junior, mid, senior, unspecified")
    skills: list[JobSkill] = Field(description="Skills the posting requires")
    unmatched_terms: list[str] = Field(
        description="Technologies mentioned that are not in the vocabulary"
    )


SYSTEM_PROMPT = """You read job postings and map their requirements onto a fixed skill vocabulary.

Rules:
- Every `name` MUST be copied exactly from the provided vocabulary. Never invent skill names.
- Infer implied skills: "ship LLM features to production" implies Large Language Models,
  API Development and Docker even when those words do not appear.
- importance: 1.0 when the posting lists it as required, 0.7 when it is clearly expected,
  0.4 when it is nice-to-have or a bonus.
- evidence must be a short phrase drawn from the posting itself.
- Put technologies that genuinely have no vocabulary match into unmatched_terms.
"""


def _section_importance(text: str, position: int) -> float:
    """Importance implied by the nearest preceding heading."""
    window = text[:position].lower()
    last_must = max((window.rfind(m) for m in MUST_HAVE_MARKERS), default=-1)
    last_nice = max((window.rfind(m) for m in NICE_MARKERS), default=-1)
    if last_nice > last_must:
        return 0.45
    if last_must >= 0:
        return 0.95
    return 0.7


def parse_heuristic(graph: SkillGraph, text: str) -> ParsedJob:
    """Keyword matching over the catalog vocabulary, weighted by section."""
    lowered = text.lower()
    found: dict[str, JobSkill] = {}

    for node in graph.nodes.values():
        candidates = [node.name.lower()] + [a.lower() for a in node.aliases]
        for candidate in candidates:
            if len(candidate) < 3:
                continue
            # Whole-word match (optional plural) so "api" does not fire on
            # "rapid" and "rag" does not fire on "fragile".
            match = re.search(rf"\b{re.escape(candidate)}s?\b", lowered)
            if match is None:
                continue
            position = match.start()
            importance = _section_importance(text, position)
            line_start = text.rfind("\n", 0, position) + 1
            line_end = text.find("\n", position)
            evidence = text[line_start : line_end if line_end != -1 else len(text)].strip()[:160]
            existing = found.get(node.id)
            if existing is None or importance > existing.importance:
                found[node.id] = JobSkill(
                    name=node.name, importance=importance, evidence=evidence or candidate
                )
            break

    title = ""
    first_line = text.strip().split("\n")[0].strip()
    if 0 < len(first_line) <= 90:
        title = first_line
    match = re.search(r"(?:role|position|title)\s*[:\-]\s*(.+)", text, flags=re.I)
    if match:
        title = match.group(1).strip()[:90]

    seniority = "unspecified"
    for level, markers in (
        ("senior", ("senior", "staff", "principal", "lead")),
        ("junior", ("junior", "graduate", "entry level", "entry-level", "intern")),
        ("mid", ("mid-level", "mid level", "2+ years", "3+ years")),
    ):
        if any(m in lowered for m in markers):
            seniority = level
            break

    unmatched = [
        term
        for term in UNSUPPORTED_TERMS
        if re.search(rf"(?<![\w+#]){re.escape(term)}(?![\w+#])", lowered)
    ]

    return ParsedJob(
        title=title,
        company="",
        seniority=seniority,
        skills=list(found.values()),
        unmatched_terms=unmatched,
    )


def parse_job_description(
    db: Session, graph: SkillGraph, text: str
) -> tuple[ParsedJob, LLMCallInfo]:
    llm = get_llm()
    fallback = parse_heuristic(graph, text)
    if not llm.available or not text.strip():
        return fallback, LLMCallInfo(used_llm=False)

    # Include aliases so the model maps "AWS" onto Cloud Deployment and "LoRA"
    # onto Fine-tuning, instead of reporting them as outside the vocabulary.
    vocabulary = "\n".join(
        f"- {node.name}" + (f" (also called: {', '.join(node.aliases)})" if node.aliases else "")
        for node in sorted(graph.nodes.values(), key=lambda n: n.name)
    )
    # Stable prefix in the system message, variable posting in the user message.
    system = f"{SYSTEM_PROMPT}\nSKILL VOCABULARY:\n{vocabulary}"
    parsed, info = llm.parse_json(
        schema_model=ParsedJob,
        system=system,
        user=f"JOB POSTING:\n{text.strip()[:12000]}",
        cache_scope="job_description",
        max_tokens=2500,
    )
    if parsed is None:
        return fallback, info

    # Keep only skills that resolve to real catalog entries; merge in anything
    # the deterministic pass found that the model missed.
    by_name = {node.name.lower(): node for node in graph.nodes.values()}
    cleaned: list[JobSkill] = []
    unmatched = list(parsed.unmatched_terms)
    for skill in parsed.skills:
        if skill.name.strip().lower() in by_name:
            cleaned.append(
                JobSkill(
                    name=by_name[skill.name.strip().lower()].name,
                    importance=max(0.3, min(1.0, float(skill.importance))),
                    evidence=skill.evidence[:200],
                )
            )
        elif skill.name.strip():
            unmatched.append(skill.name.strip())

    known = {s.name.lower() for s in cleaned}
    for skill in fallback.skills:
        if skill.name.lower() not in known:
            cleaned.append(skill)

    parsed.skills = cleaned
    parsed.unmatched_terms = _genuinely_uncovered(graph, cleaned, unmatched)
    if not parsed.title:
        parsed.title = fallback.title
    return parsed, info


def _genuinely_uncovered(
    graph: SkillGraph, matched: list[JobSkill], candidates: list[str]
) -> list[str]:
    """Drop "unmatched" terms the catalog actually does cover.

    The model reports anything outside the vocabulary it was shown, which used
    to include aliases and sub-topics of skills already on the list - telling
    the learner "AWS is not covered" while Cloud Deployment sat in their
    roadmap. Only terms that resolve to nothing are worth surfacing.
    """
    by_name = {node.name.lower(): node for node in graph.nodes.values()}
    covered: set[str] = set()
    for skill in matched:
        node = by_name.get(skill.name.strip().lower())
        if node is None:
            continue
        covered.add(node.name.lower())
        covered.update(a.lower() for a in node.aliases)
        covered.update(t.lower() for t in node.topics)

    uncovered: list[str] = []
    for term in candidates:
        cleaned_term = term.strip()
        if not cleaned_term:
            continue
        lowered = cleaned_term.lower()
        # Covered outright, or named inside a matched skill's alias/topic list.
        if any(lowered == c or lowered in c for c in covered):
            continue
        # Resolves to a catalog skill by the same matcher the rest of the app uses.
        if graph.match_terms([cleaned_term]):
            continue
        uncovered.append(cleaned_term)
    return sorted(set(uncovered))[:12]


def to_extracted_skills(graph: SkillGraph, parsed: ParsedJob) -> list[dict]:
    """Serialise onto catalog ids for storage on the JobTarget row."""
    by_name = {node.name.lower(): node for node in graph.nodes.values()}
    entries: list[dict] = []
    for skill in parsed.skills:
        node = by_name.get(skill.name.strip().lower())
        if node is None:
            continue
        importance = max(0.3, min(1.0, float(skill.importance)))
        entries.append(
            {
                "skill_id": node.id,
                "label": node.name,
                "importance": round(importance, 2),
                # Must-haves land near 85%, nice-to-haves near 66%.
                "target": round(min(92.0, 50.0 + 35.0 * importance), 1),
                "evidence": skill.evidence,
                "matched_via": "catalog",
            }
        )
    return entries
