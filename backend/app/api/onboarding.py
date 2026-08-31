"""Conversational onboarding.

The learner types how they actually talk. Each turn we re-extract a structured
profile from the whole transcript, show them what we understood, and ask for
the single most useful missing detail. Nothing is committed until they finish.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..ai.extraction import (
    ExtractedProfile,
    extract_profile,
    missing_fields,
    resolve_role_id,
    resolve_skills,
)
from ..ai.llm import get_llm
from ..database import get_db
from ..engine.adaptation import regenerate_path
from ..engine.learner_model import record_self_report
from ..engine.skill_graph import get_skill_graph
from ..models import Learner, Role
from ..schemas import (
    OnboardingCompleteRequest,
    OnboardingCompleteResponse,
    OnboardingMessageRequest,
    OnboardingMessageResponse,
)
from ..seed.skills import DEFAULT_ROLE_ID
from ..models import User
from .deps import current_user, serialize_learner

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])

DEMO_SCRIPT = (
    "I'm Priya and I want to become an AI engineer. I know Python well and I've done some "
    "basic machine learning with scikit-learn, but I haven't worked with deep learning, "
    "LLMs, RAG or deployment. I can spend about 8 hours per week and I'd like to be ready "
    "in around 5 months. I learn best from videos and hands-on projects."
)

REPLY_SYSTEM = """You are onboarding a learner onto a personalised learning-path platform.

You will be given (a) what the system extracted from their messages so far and (b) what is
still missing. Write a short reply, 2-3 sentences:
1. Reflect back what you understood, using their actual skills and level.
2. Ask for the single most useful missing detail, if any.
Be warm but efficient. No markdown, no bullet lists, no greetings like "Hello there!".
If nothing is missing, say they are ready and what happens next.
"""

MISSING_QUESTIONS = {
    "goal": "Which role or outcome are you aiming for - for example AI Engineer, ML Engineer or Data Scientist?",
    "weekly_hours": "Roughly how many hours a week can you put into this?",
    "skills": "What can you already do today? Even a rough list helps me skip what you know.",
}


def _transcript(messages) -> str:
    return "\n".join(m.content for m in messages if m.role == "user")


def _draft(db: Session, profile: ExtractedProfile, override_role_id: str | None = None) -> dict:
    graph = get_skill_graph(db)
    role_id = override_role_id or resolve_role_id(db, profile.target_role)
    resolved = resolve_skills(graph, profile.skills)
    role = db.get(Role, role_id) if role_id else None
    return {
        "name": profile.name,
        "goal_summary": profile.goal_summary,
        "target_role_id": role_id,
        "target_role_title": role.title if role else profile.target_role,
        "experience_level": profile.experience_level,
        "weekly_hours": profile.weekly_hours,
        "target_weeks": profile.target_weeks,
        "interests": profile.interests,
        "preferred_formats": profile.preferred_formats,
        "skills": [
            {
                "skill_id": skill_id,
                "name": graph.name(skill_id),
                "proficiency": float(data["proficiency"]),
                "stated": bool(data["stated"]),
            }
            for skill_id, data in sorted(
                resolved.items(), key=lambda kv: -kv[1]["proficiency"]
            )
        ],
        "missing": missing_fields(profile, role_id),
    }


def _compose_reply(
    draft: dict, profile: ExtractedProfile, extraction_used_llm: bool = False
) -> tuple[str, str]:
    """Return (reply_text, source).

    Onboarding is the most latency-sensitive screen in the product, and a
    second round-trip just to phrase the reply doubled it. The extraction call
    already returns `follow_up_question`, so when the model has answered we
    compose the reply from data we hold plus that question - one call, not two.
    """
    known = [s["name"] for s in draft["skills"] if s["stated"]][:3]
    gaps = [s["name"] for s in draft["skills"] if not s["stated"]][:3]
    missing = draft["missing"]

    llm = get_llm()
    if llm.available and not extraction_used_llm:
        # The rule-based extractor produced the draft, so there is no
        # model-written follow-up to reuse; spend one call on the reply.
        summary = {
            "goal": draft["target_role_title"] or "(not stated)",
            "level": draft["experience_level"],
            "known_skills": known,
            "stated_gaps": gaps,
            "weekly_hours": draft["weekly_hours"],
            "target_weeks": draft["target_weeks"],
            "missing": missing,
        }
        text, _info = llm.complete_text(
            system=REPLY_SYSTEM,
            messages=[{"role": "user", "content": f"EXTRACTED: {summary}"}],
            cache_scope="onboarding_reply",
            max_tokens=400,
        )
        if text:
            return text, "llm"

    parts: list[str] = []
    if draft["target_role_title"]:
        parts.append(f"Got it - targeting {draft['target_role_title']}.")
    if known:
        parts.append(f"I've recorded {', '.join(known)} as things you can already do.")
    if gaps:
        parts.append(f"I've flagged {', '.join(gaps)} as gaps to close.")
    if profile.follow_up_question.strip():
        parts.append(profile.follow_up_question.strip())
    elif missing:
        parts.append(MISSING_QUESTIONS.get(missing[0], "Anything else I should know?"))
    else:
        parts.append("That's everything I need - I can build your roadmap now.")
    return " ".join(parts), "llm" if extraction_used_llm else "deterministic"


@router.post("/message", response_model=OnboardingMessageResponse)
def onboarding_message(
    payload: OnboardingMessageRequest, db: Session = Depends(get_db)
) -> OnboardingMessageResponse:
    graph = get_skill_graph(db)
    text = _transcript(payload.messages)
    profile, info = extract_profile(db, graph, text)
    draft = _draft(db, profile)
    reply, reply_source = _compose_reply(draft, profile, extraction_used_llm=info.used_llm)
    ready = not draft["missing"]
    return OnboardingMessageResponse(
        reply=reply,
        draft=draft,
        ready=ready,
        ai_source="llm" if (info.used_llm or reply_source == "llm") else "deterministic",
    )


def _create_learner(
    db: Session,
    *,
    owner: User,
    profile: ExtractedProfile,
    draft: dict,
    transcript_messages: list[dict],
    overrides: OnboardingCompleteRequest | None,
    is_demo: bool = False,
    ai_used: bool = False,
) -> Learner:
    graph = get_skill_graph(db)

    role_id = draft["target_role_id"] or DEFAULT_ROLE_ID
    if overrides and overrides.target_role_id:
        if db.get(Role, overrides.target_role_id) is None:
            raise HTTPException(status_code=400, detail="Unknown target_role_id")
        role_id = overrides.target_role_id

    weekly_hours = draft["weekly_hours"] or 6.0
    if overrides and overrides.weekly_hours:
        weekly_hours = overrides.weekly_hours

    target_weeks = draft["target_weeks"] or 16
    if overrides and overrides.target_weeks:
        target_weeks = overrides.target_weeks

    formats = draft["preferred_formats"]
    if overrides and overrides.preferred_formats:
        formats = overrides.preferred_formats

    name = draft["name"] or owner.display_name or owner.username or "Learner"
    if overrides and overrides.name:
        name = overrides.name

    learner = Learner(
        id=f"lnr-{uuid.uuid4().hex[:12]}",
        user_id=owner.id,
        name=name,
        goal_text="\n".join(m["content"] for m in transcript_messages if m["role"] == "user"),
        goal_summary=draft["goal_summary"],
        target_role_id=role_id,
        experience_level=draft["experience_level"],
        weekly_hours=float(weekly_hours),
        target_weeks=int(target_weeks),
        interests=list(draft["interests"]),
        preferences={"formats": list(formats)},
        onboarding_transcript=transcript_messages,
        profile_source="llm" if ai_used else "deterministic",
        is_demo=is_demo,
    )
    db.add(learner)
    db.flush()

    for entry in draft["skills"]:
        if entry["skill_id"] not in graph:
            continue
        detail = (
            "Stated during onboarding"
            if entry["stated"]
            else "Named as a gap during onboarding"
        )
        record_self_report(db, learner.id, entry["skill_id"], entry["proficiency"], detail)

    db.flush()
    db.commit()
    return learner


@router.post("/complete", response_model=OnboardingCompleteResponse)
def onboarding_complete(
    payload: OnboardingCompleteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> OnboardingCompleteResponse:
    graph = get_skill_graph(db)
    text = _transcript(payload.messages)
    if not text.strip():
        raise HTTPException(status_code=400, detail="At least one learner message is required")

    profile, info = extract_profile(db, graph, text)
    draft = _draft(db, profile, override_role_id=payload.target_role_id)
    transcript = [{"role": m.role, "content": m.content} for m in payload.messages]

    learner = _create_learner(
        db,
        owner=user,
        profile=profile,
        draft=draft,
        transcript_messages=transcript,
        overrides=payload,
        ai_used=info.used_llm,
    )
    path, _, _ = regenerate_path(
        db, learner, trigger="initial", headline="Initial roadmap generated from your profile."
    )
    return OnboardingCompleteResponse(
        learner=serialize_learner(db, learner),
        path_version=path.version,
        summary=path.summary or {},
        ai_source="llm" if info.used_llm else "deterministic",
    )


@router.post("/demo", response_model=OnboardingCompleteResponse)
def onboarding_demo(
    db: Session = Depends(get_db), user: User = Depends(current_user)
) -> OnboardingCompleteResponse:
    """Create the canonical demo learner in one call.

    Uses the same extraction and planning code path as a real signup - it just
    supplies the script for you.
    """
    graph = get_skill_graph(db)
    profile, info = extract_profile(db, graph, DEMO_SCRIPT)
    draft = _draft(db, profile)
    transcript = [{"role": "user", "content": DEMO_SCRIPT}]
    learner = _create_learner(
        db,
        owner=user,
        profile=profile,
        draft=draft,
        transcript_messages=transcript,
        overrides=None,
        is_demo=True,
        ai_used=info.used_llm,
    )
    path, _, _ = regenerate_path(
        db, learner, trigger="initial", headline="Initial roadmap generated from your profile."
    )
    return OnboardingCompleteResponse(
        learner=serialize_learner(db, learner),
        path_version=path.version,
        summary=path.summary or {},
        ai_source="llm" if info.used_llm else "deterministic",
    )
