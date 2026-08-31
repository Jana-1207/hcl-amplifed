"""End-to-end test of the demo scenario.

Runs the complete workflow the product is built around, with no LLM key set,
proving the deterministic path satisfies every acceptance criterion.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

@pytest.fixture(scope="module")
def client():
    """A signed-in client.

    Every learner route is account-scoped, so the suite authenticates once and
    keeps the bearer token on the client for the rest of the module.
    """
    from app.main import app

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/auth/signup", json={"name": "demo-runner", "password": "correct horse 9"}
        )
        assert response.status_code == 201, response.text
        test_client.headers.update({"Authorization": f"Bearer {response.json()['token']}"})
        yield test_client


@pytest.fixture(scope="module")
def learner(client):
    response = client.post("/api/onboarding/demo")
    assert response.status_code == 200, response.text
    return response.json()["learner"]


def test_health_and_meta(client):
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    assert meta["catalog"]["skills"] > 30
    assert meta["catalog"]["resources"] > 50
    assert meta["ai"]["mode"] in {"llm", "deterministic"}


def test_conversational_onboarding_extracts_structure(client):
    response = client.post(
        "/api/onboarding/message",
        json={
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "I want to become an AI engineer. I know Python and basic machine "
                        "learning but I haven't worked with deep learning or deployment. "
                        "I can spend 8 hours per week."
                    ),
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    draft = body["draft"]
    assert draft["target_role_id"] == "ai-engineer"
    assert draft["weekly_hours"] == 8.0
    by_id = {s["skill_id"]: s for s in draft["skills"]}
    # Claimed skills are recorded as known...
    assert by_id["python"]["stated"] is True
    assert by_id["python"]["proficiency"] >= 50
    # ...and negated clauses are recorded as gaps, not as knowledge.
    assert by_id["neural-networks"]["stated"] is False
    assert by_id["neural-networks"]["proficiency"] <= 10
    assert body["ready"] is True


def test_profile_has_three_proficiency_channels(client, learner):
    profile = client.get(f"/api/learners/{learner['id']}").json()
    skills = {s["skill_id"]: s for s in profile["skills"]}
    assert skills["python"]["self_reported"] is not None
    assert skills["python"]["assessed"] is None
    assert skills["python"]["estimated"] > 0
    # Prerequisite implication: never explicitly mentioned, but inferred.
    assert skills["statistics"]["estimated"] > 0
    assert profile["goal_coverage"] > 0


def test_gap_analysis_ranks_priorities(client, learner):
    gaps = client.get(f"/api/learners/{learner['id']}/gaps").json()
    assert gaps["goal_title"] == "AI Engineer"
    assert gaps["buckets"]["missing"]
    priorities = [g["priority"] for g in gaps["priority_gaps"]]
    assert priorities == sorted(priorities, reverse=True)
    # Everything the learner needs, including transitive prerequisites.
    ids = {g["skill_id"] for g in gaps["items"]}
    assert {"transformers", "rag", "backpropagation", "docker"} <= ids


def test_roadmap_respects_prerequisites(client, learner):
    path = client.get(f"/api/learners/{learner['id']}/path").json()
    assert path["version"] >= 1
    assert len(path["phases"]) >= 4
    sequence = [s["skill_id"] for p in path["phases"] for s in p["skills"]]
    position = {sid: i for i, sid in enumerate(sequence)}
    # Prerequisite ordering must hold for every pair present in the path.
    catalog = {s["id"]: s for s in client.get("/api/catalog/skills").json()}
    for skill_id, index in position.items():
        for prereq in catalog[skill_id]["prerequisites"]:
            if prereq in position:
                assert position[prereq] < index, f"{prereq} must precede {skill_id}"
    assert path["next_action"] is not None
    assert path["next_action"]["reasons"]


def test_every_resource_recommendation_is_explained(client, learner):
    recommendations = client.get(f"/api/learners/{learner['id']}/recommendations").json()
    assert recommendations["items"]
    for item in recommendations["items"]:
        assert item["reasons"], f"{item['title']} has no explanation"
        assert set(item["components"]) == {
            "skill_gap",
            "goal_relevance",
            "prerequisite_fit",
            "difficulty_fit",
            "preference_fit",
            "time_fit",
        }
        assert item["score"] > 0


def test_poor_assessment_inserts_revision(client, learner):
    learner_id = learner["id"]
    before = client.get(f"/api/learners/{learner_id}/path").json()
    before_version = before["version"]

    start = client.post(
        f"/api/learners/{learner_id}/assessments", json={"skill_id": "backpropagation"}
    )
    assert start.status_code == 200, start.text
    assessment_id = start.json()["assessment_id"]
    question = start.json()["question"]

    completed = None
    for _ in range(10):
        # Answer everything wrong on purpose.
        response = client.post(
            f"/api/assessments/{assessment_id}/answer",
            json={"question_id": question["question_id"], "selected_index": 3},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        if body["completed"]:
            completed = body
            break
        question = body["next_question"]

    assert completed is not None
    result = completed["result"]
    assert result["estimated_proficiency"] < 40
    adaptation = completed["adaptation"]
    assert adaptation is not None
    assert adaptation["path_version"] > before_version
    assert adaptation["revision"]["changes"]

    after = client.get(f"/api/learners/{learner_id}/path").json()
    after_sequence = [s["skill_id"] for p in after["phases"] for s in p["skills"]]
    assert "backpropagation" in after_sequence

    # The measured weakness must now be flagged as revision in the roadmap.
    flagged = [
        s
        for p in after["phases"]
        for s in p["skills"]
        if s["skill_id"] == "backpropagation"
    ]
    assert flagged and flagged[0]["is_revision"] is True

    # And remediation material is now surfaced for it.
    recs = client.get(
        f"/api/learners/{learner_id}/recommendations", params={"skill_id": "backpropagation"}
    ).json()
    assert any(item["is_remediation"] for item in recs["items"])


def test_already_known_shortens_the_path(client, learner):
    learner_id = learner["id"]
    before = client.get(f"/api/learners/{learner_id}/path").json()
    before_skills = {s["skill_id"] for p in before["phases"] for s in p["skills"]}
    assert "cnn" in before_skills

    response = client.post(
        f"/api/learners/{learner_id}/feedback",
        json={"kind": "already_known", "skill_id": "cnn", "value": 85},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["path_version"] > before["version"]

    after = client.get(f"/api/learners/{learner_id}/path").json()
    after_skills = {s["skill_id"] for p in after["phases"] for s in p["skills"]}
    assert "cnn" not in after_skills
    assert any(s["skill_id"] == "cnn" for s in after["skipped"])


def test_availability_change_reschedules(client, learner):
    learner_id = learner["id"]
    before = client.get(f"/api/learners/{learner_id}/path").json()
    response = client.post(
        f"/api/learners/{learner_id}/feedback",
        json={"kind": "availability_change", "value": 4},
    )
    assert response.status_code == 200, response.text
    after = client.get(f"/api/learners/{learner_id}/path").json()
    assert after["summary"]["weekly_hours"] == 4
    assert after["summary"]["total_weeks"] > before["summary"]["total_weeks"]


def test_completing_a_resource_updates_the_model(client, learner):
    learner_id = learner["id"]
    path = client.get(f"/api/learners/{learner_id}/path").json()
    resource = path["phases"][0]["resources"][0]

    response = client.post(
        f"/api/learners/{learner_id}/activities",
        json={"resource_id": resource["resource_id"], "status": "completed", "rating": 5},
    )
    assert response.status_code == 200, response.text

    activities = client.get(f"/api/learners/{learner_id}/activities").json()
    assert any(a["resource_id"] == resource["resource_id"] for a in activities)

    dashboard = client.get(f"/api/learners/{learner_id}/dashboard").json()
    assert dashboard["stats"]["resources_completed"] >= 1
    assert dashboard["stats"]["hours_invested"] > 0


def test_assistant_answers_and_acts(client, learner):
    learner_id = learner["id"]
    why = client.post(
        f"/api/learners/{learner_id}/chat", json={"message": "Why am I learning Transformers?"}
    )
    assert why.status_code == 200, why.text
    assert "Transformer" in why.json()["reply"] or "transformer" in why.json()["reply"].lower()

    hours = client.post(
        f"/api/learners/{learner_id}/chat", json={"message": "I only have 6 hours this week"}
    )
    body = hours.json()
    assert body["action"] is not None
    assert body["action"]["kind"] == "change_availability"

    path = client.get(f"/api/learners/{learner_id}/path").json()
    assert path["summary"]["weekly_hours"] == 6

    history = client.get(f"/api/learners/{learner_id}/chat").json()
    assert len(history) >= 4


def test_job_description_mode(client, learner):
    learner_id = learner["id"]
    posting = """Senior AI Engineer at Northwind Labs

    Requirements:
    - Strong Python and PyTorch
    - Experience with Transformers and fine-tuning
    - Building RAG pipelines with vector databases
    - FastAPI services, Docker and AWS deployment
    - Kubernetes and Terraform

    Nice to have:
    - MLOps and model monitoring experience
    """
    response = client.post(f"/api/learners/{learner_id}/jobs", json={"text": posting})
    assert response.status_code == 200, response.text
    analysis = response.json()
    matched_ids = {m["skill_id"] for m in analysis["matched"]}
    assert {"python", "pytorch", "transformers", "rag", "docker", "cloud"} <= matched_ids
    assert analysis["roadmap_preview"]
    assert 0 <= analysis["readiness"] <= 100

    adopt = client.post(f"/api/learners/{learner_id}/jobs/{analysis['job_id']}/adopt")
    assert adopt.status_code == 200, adopt.text

    path = client.get(f"/api/learners/{learner_id}/path").json()
    assert path["goal_title"] == analysis["title"]

    release = client.delete(f"/api/learners/{learner_id}/jobs/{analysis['job_id']}/adopt")
    assert release.status_code == 200, release.text
    assert client.get(f"/api/learners/{learner_id}/path").json()["goal_title"] == "AI Engineer"


def test_revision_history_is_auditable(client, learner):
    revisions = client.get(f"/api/learners/{learner['id']}/path/revisions").json()
    assert len(revisions) >= 3
    triggers = {r["trigger"] for r in revisions}
    assert "assessment_completed" in triggers
    assert "already_known" in triggers
    for revision in revisions:
        assert revision["headline"]


def test_unknown_learner_returns_404(client):
    assert client.get("/api/learners/does-not-exist").status_code == 404


def test_invalid_payload_returns_422(client, learner):
    response = client.post(
        f"/api/learners/{learner['id']}/activities",
        json={"resource_id": "res-python-tutorial", "status": "banana"},
    )
    assert response.status_code == 422


def test_negation_scopes_across_a_comma_list(client):
    """A single "haven't" governs every item in the list that follows it."""
    response = client.post(
        "/api/onboarding/message",
        json={
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "I want to become an AI engineer. I know Python well and basic machine "
                        "learning but I haven't worked with deep learning, LLMs, RAG or "
                        "deployment. I can spend 8 hours per week."
                    ),
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    by_id = {s["skill_id"]: s for s in response.json()["draft"]["skills"]}
    for skill_id in ("neural-networks", "llm", "rag", "cloud"):
        assert by_id[skill_id]["stated"] is False, f"{skill_id} should be a gap, not a claim"
        assert by_id[skill_id]["proficiency"] <= 10
    assert by_id["python"]["proficiency"] >= 60
    assert by_id["ml-foundations"]["proficiency"] < by_id["python"]["proficiency"]
