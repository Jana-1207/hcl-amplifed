"""Accounts and sessions.

Sign up, log in, log out, and "who am I". Sessions are bearer tokens: the
client sends `Authorization: Bearer <token>`, and only the token's digest is
stored server-side.

Login failures are deliberately indistinguishable - the same message and the
same amount of work whether the username exists or the password is wrong - so
the endpoint cannot be used to enumerate accounts.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuthSession, Learner, User, utcnow
from ..schemas import AuthResponse, LoginRequest, SessionResponse, SignupRequest, UserOut
from ..security import (
    hash_password,
    new_session_token,
    normalise_username,
    password_problem,
    session_expiry,
    verify_password,
)
from .deps import current_session, current_user, iso

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS = "That name and password combination is not recognised."


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name or user.username,
        "created_at": iso(user.created_at) or "",
        "last_login_at": iso(user.last_login_at),
    }


def latest_learner_id(db: Session, user_id: str) -> str | None:
    """The account's most recent profile, so returning users skip onboarding."""
    learner = db.scalar(
        select(Learner)
        .where(Learner.user_id == user_id)
        .order_by(Learner.created_at.desc())
        .limit(1)
    )
    return learner.id if learner else None


def _issue_session(db: Session, user: User) -> tuple[str, AuthSession]:
    token, digest = new_session_token()
    session = AuthSession(
        id=f"ses-{uuid.uuid4().hex[:12]}",
        user_id=user.id,
        token_hash=digest,
        expires_at=session_expiry(),
    )
    db.add(session)
    db.flush()
    return token, session


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    username = normalise_username(payload.name)
    if len(username) < 2:
        raise HTTPException(status_code=422, detail="Name must be at least 2 characters.")

    problem = password_problem(payload.password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)

    if db.scalar(select(User).where(User.username == username)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That name is already taken. Try logging in instead.",
        )

    user = User(
        id=f"usr-{uuid.uuid4().hex[:12]}",
        username=username,
        display_name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()

    token, session = _issue_session(db, user)
    db.commit()
    logger.info("New account created: %s", user.username)

    return AuthResponse(
        token=token,
        expires_at=iso(session.expires_at) or "",
        user=UserOut(**serialize_user(user)),
        learner_id=None,
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    username = normalise_username(payload.name)
    user = db.scalar(select(User).where(User.username == username))

    # Verify against a dummy hash when the user does not exist so that both
    # branches cost the same and neither reveals whether the name is taken.
    stored = user.password_hash if user else hash_password("not-a-real-password")
    if not verify_password(payload.password, stored) or user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS
        )

    user.last_login_at = utcnow()
    token, session = _issue_session(db, user)
    db.commit()

    return AuthResponse(
        token=token,
        expires_at=iso(session.expires_at) or "",
        user=UserOut(**serialize_user(user)),
        learner_id=latest_learner_id(db, user.id),
    )


@router.get("/me", response_model=SessionResponse)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)) -> SessionResponse:
    return SessionResponse(
        user=UserOut(**serialize_user(user)),
        learner_id=latest_learner_id(db, user.id),
    )


@router.post("/logout")
def logout(
    session: AuthSession = Depends(current_session), db: Session = Depends(get_db)
) -> dict:
    db.delete(session)
    db.commit()
    return {"ok": True}


@router.post("/logout-everywhere")
def logout_everywhere(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    removed = db.query(AuthSession).filter(AuthSession.user_id == user.id).delete()
    db.commit()
    return {"ok": True, "sessions_ended": removed}
