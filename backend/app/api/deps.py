"""Shared route dependencies and serialisation helpers."""

from __future__ import annotations

from datetime import datetime

from fastapi import Depends, HTTPException, Path, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engine.adaptation import goal_title_for
from ..models import AuthSession, Learner, LearningPath, PathRevision, User, utcnow
from ..security import token_digest

UNAUTHENTICATED = "Sign in to continue."


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def current_session(
    request: Request, db: Session = Depends(get_db)
) -> AuthSession:
    """Resolve the bearer token to a live session, or reject with 401."""
    token = _bearer_token(request)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=UNAUTHENTICATED,
            headers={"WWW-Authenticate": "Bearer"},
        )

    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_digest(token)))
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=UNAUTHENTICATED,
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = utcnow()
    if session.expires_at <= now:
        # Expired sessions are removed on sight rather than accumulating.
        db.delete(session)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session.last_seen_at = now
    db.flush()
    return session


def current_user(session: AuthSession = Depends(current_session)) -> User:
    return session.user


def get_learner(
    learner_id: str = Path(min_length=1, max_length=64),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Learner:
    """Load a learner the signed-in account owns.

    A learner belonging to someone else returns 404 rather than 403: a 403
    would confirm the id exists, which is enough to enumerate other accounts'
    profiles.
    """
    learner = db.get(Learner, learner_id)
    if learner is None or learner.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Learner {learner_id} not found"
        )
    return learner


def iso(value: datetime | None) -> str | None:
    """Serialise a stored naive-UTC timestamp as an explicit UTC instant."""
    return value.isoformat() + "Z" if value else None


def serialize_learner(db: Session, learner: Learner) -> dict:
    # goal_title_for resolves an adopted job description first, then the role.
    # If neither is set it returns a placeholder, so fall back to the learner's
    # own words rather than showing "your goal" as a title.
    title = goal_title_for(db, learner)
    return {
        "id": learner.id,
        "name": learner.name,
        "goal_text": learner.goal_text,
        "goal_summary": learner.goal_summary,
        "target_role_id": learner.target_role_id,
        "target_role_title": title if title != "your goal" else (learner.goal_summary or "Custom goal"),
        "experience_level": learner.experience_level,
        "weekly_hours": learner.weekly_hours,
        "target_weeks": learner.target_weeks,
        "interests": list(learner.interests or []),
        "preferences": dict(learner.preferences or {}),
        "profile_source": learner.profile_source,
        "created_at": iso(learner.created_at) or "",
        "is_demo": learner.is_demo,
    }


def serialize_revision(revision: PathRevision | None) -> dict | None:
    if revision is None:
        return None
    return {
        "id": revision.id,
        "from_version": revision.from_version,
        "to_version": revision.to_version,
        "trigger": revision.trigger,
        "headline": revision.headline,
        "changes": list(revision.changes or []),
        "created_at": iso(revision.created_at) or "",
    }


def latest_revision(db: Session, learner_id: str) -> PathRevision | None:
    return (
        db.query(PathRevision)
        .filter(PathRevision.learner_id == learner_id)
        .order_by(PathRevision.created_at.desc(), PathRevision.to_version.desc())
        .first()
    )


def active_path_or_404(db: Session, learner_id: str) -> LearningPath:
    path = (
        db.query(LearningPath)
        .filter(LearningPath.learner_id == learner_id, LearningPath.is_active.is_(True))
        .order_by(LearningPath.version.desc())
        .first()
    )
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No learning path has been generated for this learner yet",
        )
    return path
