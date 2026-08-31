"""Accounts, sessions, and the isolation they are supposed to provide.

The interesting assertions here are not "login works" but the ones that stop
auth being decorative: unauthenticated calls are rejected, one account cannot
read or mutate another's learner, and logging out actually ends the session.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, name: str, password: str = "correct horse 9") -> dict:
    response = client.post("/api/auth/signup", json={"name": name, "password": password})
    assert response.status_code == 201, response.text
    return response.json()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Signing up
# ---------------------------------------------------------------------------


def test_signup_returns_a_usable_session(client):
    body = register(client, "ada")
    assert body["token"]
    assert body["user"]["username"] == "ada"
    assert body["user"]["display_name"] == "ada"
    assert body["learner_id"] is None, "a brand new account has no profile yet"

    me = client.get("/api/auth/me", headers=auth(body["token"]))
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "ada"


def test_password_is_never_returned_or_stored_in_the_clear(client):
    body = register(client, "grace", password="hunter2 hunter2")
    assert "password" not in str(body).lower() or "hunter2" not in str(body)

    from app.database import SessionLocal
    from app.models import User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "grace").one()
        assert "hunter2" not in user.password_hash
        assert user.password_hash.startswith("pbkdf2_sha256$")
    finally:
        db.close()


def test_usernames_are_case_insensitive_and_unique(client):
    register(client, "Katherine")
    clash = client.post(
        "/api/auth/signup", json={"name": "katherine", "password": "another one 12"}
    )
    assert clash.status_code == 409
    assert "already taken" in clash.json()["detail"]


def test_short_passwords_are_rejected(client):
    response = client.post("/api/auth/signup", json={"name": "shorty", "password": "abc"})
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Logging in
# ---------------------------------------------------------------------------


def test_login_succeeds_and_finds_the_existing_profile(client):
    created = register(client, "linus")
    demo = client.post("/api/onboarding/demo", headers=auth(created["token"]))
    assert demo.status_code == 200, demo.text
    learner_id = demo.json()["learner"]["id"]

    again = client.post(
        "/api/auth/login", json={"name": "LINUS", "password": "correct horse 9"}
    )
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["token"] != created["token"], "each login gets its own session"
    assert body["learner_id"] == learner_id, "returning users skip onboarding"


def test_wrong_password_and_unknown_user_are_indistinguishable(client):
    register(client, "margaret")

    wrong = client.post("/api/auth/login", json={"name": "margaret", "password": "not it at all"})
    missing = client.post("/api/auth/login", json={"name": "nobody-here", "password": "not it at all"})

    assert wrong.status_code == missing.status_code == 401
    assert wrong.json()["detail"] == missing.json()["detail"]


# ---------------------------------------------------------------------------
# Session enforcement
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "method,path",
    [
        ("post", "/api/onboarding/demo"),
        ("get", "/api/learners"),
        ("get", "/api/learners/lnr-anything"),
        ("get", "/api/learners/lnr-anything/dashboard"),
        ("post", "/api/learners/lnr-anything/chat"),
    ],
)
def test_protected_routes_reject_anonymous_callers(client, method, path):
    response = (
        client.post(path, json={}) if method == "post" else client.get(path)
    )
    assert response.status_code == 401, f"{path} should require a session"


def test_public_routes_stay_open(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/meta").status_code == 200
    assert client.get("/api/catalog/skills").status_code == 200


def test_a_garbage_token_is_rejected(client):
    assert client.get("/api/learners", headers=auth("not-a-real-token")).status_code == 401
    assert client.get("/api/learners", headers={"Authorization": "Basic xyz"}).status_code == 401


def test_logout_ends_the_session(client):
    body = register(client, "alan")
    headers = auth(body["token"])
    assert client.get("/api/learners", headers=headers).status_code == 200

    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/learners", headers=headers).status_code == 401


def test_expired_sessions_are_rejected_and_cleaned_up(client):
    from datetime import timedelta

    from app.database import SessionLocal
    from app.models import AuthSession, utcnow
    from app.security import token_digest

    body = register(client, "edsger")
    digest = token_digest(body["token"])

    db = SessionLocal()
    try:
        session = db.query(AuthSession).filter(AuthSession.token_hash == digest).one()
        session.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()

    response = client.get("/api/learners", headers=auth(body["token"]))
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()

    db = SessionLocal()
    try:
        assert db.query(AuthSession).filter(AuthSession.token_hash == digest).count() == 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Account isolation - the point of the whole feature
# ---------------------------------------------------------------------------


def test_one_account_cannot_see_or_touch_anothers_learner(client):
    alice = register(client, "alice")
    bob = register(client, "bob")

    created = client.post("/api/onboarding/demo", headers=auth(alice["token"]))
    learner_id = created.json()["learner"]["id"]

    # Alice can use her own profile.
    assert client.get(f"/api/learners/{learner_id}", headers=auth(alice["token"])).status_code == 200

    # Bob gets 404, not 403 - a 403 would confirm the id exists.
    for path in (
        f"/api/learners/{learner_id}",
        f"/api/learners/{learner_id}/dashboard",
        f"/api/learners/{learner_id}/path",
        f"/api/learners/{learner_id}/gaps",
    ):
        assert client.get(path, headers=auth(bob["token"])).status_code == 404, path

    mutate = client.post(
        f"/api/learners/{learner_id}/feedback",
        json={"kind": "already_known", "skill_id": "cnn", "value": 80},
        headers=auth(bob["token"]),
    )
    assert mutate.status_code == 404


def test_the_learner_list_only_shows_your_own_profiles(client):
    carol = register(client, "carol")
    dave = register(client, "dave")

    client.post("/api/onboarding/demo", headers=auth(carol["token"]))

    assert len(client.get("/api/learners", headers=auth(carol["token"])).json()) == 1
    assert client.get("/api/learners", headers=auth(dave["token"])).json() == []


def test_assessments_are_account_scoped(client):
    owner = register(client, "erin")
    intruder = register(client, "frank")

    learner_id = client.post("/api/onboarding/demo", headers=auth(owner["token"])).json()["learner"]["id"]
    started = client.post(
        f"/api/learners/{learner_id}/assessments",
        json={"skill_id": "python"},
        headers=auth(owner["token"]),
    )
    assert started.status_code == 200, started.text
    assessment_id = started.json()["assessment_id"]
    question = started.json()["question"]

    # These routes key off an assessment id, not a learner id, so they need
    # their own ownership check.
    assert client.get(f"/api/assessments/{assessment_id}", headers=auth(intruder["token"])).status_code == 404
    hijack = client.post(
        f"/api/assessments/{assessment_id}/answer",
        json={"question_id": question["question_id"], "selected_index": 0},
        headers=auth(intruder["token"]),
    )
    assert hijack.status_code == 404

    # The real owner is unaffected.
    ok = client.post(
        f"/api/assessments/{assessment_id}/answer",
        json={"question_id": question["question_id"], "selected_index": 0},
        headers=auth(owner["token"]),
    )
    assert ok.status_code == 200
