"""Pydantic request/response contracts for the HTTP API.

Deeply nested, engine-generated structures (roadmap phases, score breakdowns)
are typed as `dict` at the leaves: they are produced by a single code path,
serialised verbatim, and the frontend has matching TypeScript types. Everything
the client *sends* is strictly validated.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------


class AIStatus(BaseModel):
    enabled: bool
    provider: str | None = None
    provider_label: str | None = None
    model: str | None = None
    mode: Literal["llm", "deterministic"]
    # True/False once a live round-trip has been attempted, None before that.
    verified: bool | None = None
    # True while the circuit breaker is holding calls back after failures.
    paused: bool = False
    error: str | None = None


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class SignupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64, description="Login handle and display name")
    password: str = Field(min_length=8, max_length=200)


class LoginRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    created_at: str
    last_login_at: str | None = None


class AuthResponse(BaseModel):
    token: str
    expires_at: str
    user: UserOut
    # The learner profile this account already built, if any, so the client can
    # skip onboarding on a returning login.
    learner_id: str | None = None


class SessionResponse(BaseModel):
    user: UserOut
    learner_id: str | None = None


class RoleOut(BaseModel):
    id: str
    title: str
    description: str


class MetaResponse(BaseModel):
    app_name: str
    version: str
    ai: AIStatus
    catalog: dict[str, int]
    roles: list[RoleOut]


# ---------------------------------------------------------------------------
# Onboarding
# ---------------------------------------------------------------------------


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class OnboardingMessageRequest(BaseModel):
    messages: list[ChatTurn] = Field(min_length=1, max_length=40)


class ExtractedSkillOut(BaseModel):
    skill_id: str
    name: str
    proficiency: float
    stated: bool


class DraftProfile(BaseModel):
    name: str
    goal_summary: str
    target_role_id: str | None
    target_role_title: str
    experience_level: str
    weekly_hours: float
    target_weeks: int
    interests: list[str]
    preferred_formats: list[str]
    skills: list[ExtractedSkillOut]
    missing: list[str]


class OnboardingMessageResponse(BaseModel):
    reply: str
    draft: DraftProfile
    ready: bool
    ai_source: Literal["llm", "deterministic"]


class OnboardingCompleteRequest(BaseModel):
    messages: list[ChatTurn] = Field(min_length=1, max_length=40)
    name: str | None = Field(default=None, max_length=120)
    target_role_id: str | None = None
    weekly_hours: float | None = Field(default=None, ge=0.5, le=80)
    target_weeks: int | None = Field(default=None, ge=1, le=260)
    preferred_formats: list[str] | None = None

    @field_validator("preferred_formats")
    @classmethod
    def _valid_formats(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        allowed = {"video", "reading", "interactive", "project"}
        return [v for v in value if v in allowed]


class LearnerOut(BaseModel):
    id: str
    name: str
    goal_text: str
    goal_summary: str
    target_role_id: str | None
    target_role_title: str
    experience_level: str
    weekly_hours: float
    target_weeks: int
    interests: list[str]
    preferences: dict
    profile_source: str
    created_at: str
    is_demo: bool


class OnboardingCompleteResponse(BaseModel):
    learner: LearnerOut
    path_version: int
    summary: dict
    ai_source: Literal["llm", "deterministic"]


# ---------------------------------------------------------------------------
# Profile / skills / gaps
# ---------------------------------------------------------------------------


class SkillStateOut(BaseModel):
    skill_id: str
    name: str
    category: str
    description: str
    difficulty: int
    self_reported: float | None
    assessed: float | None
    estimated: float
    confidence: float
    evidence: list[dict]
    target: float | None = None
    gap: float | None = None
    status: str | None = None
    is_required: bool = False


class ProfileResponse(BaseModel):
    learner: LearnerOut
    skills: list[SkillStateOut]
    goal_title: str
    goal_coverage: float
    assessments_taken: int
    resources_completed: int


class GapResponse(BaseModel):
    goal_title: str
    goal_coverage: float
    items: list[dict]
    priority_gaps: list[dict]
    blocked: list[dict]
    buckets: dict[str, list[str]]


# ---------------------------------------------------------------------------
# Path
# ---------------------------------------------------------------------------


class PathResponse(BaseModel):
    path_id: str | None
    version: int
    goal_title: str
    summary: dict
    phases: list[dict]
    skipped: list[dict]
    next_action: dict | None
    latest_revision: dict | None


class RevisionOut(BaseModel):
    id: str
    from_version: int | None
    to_version: int
    trigger: str
    headline: str
    changes: list[dict]
    created_at: str


# ---------------------------------------------------------------------------
# Resources / activities
# ---------------------------------------------------------------------------


class ActivityRequest(BaseModel):
    resource_id: str = Field(min_length=1, max_length=64)
    status: Literal["not_started", "in_progress", "completed"]
    minutes_spent: int | None = Field(default=None, ge=0, le=10000)
    rating: int | None = Field(default=None, ge=1, le=5)
    difficulty_feedback: Literal["too_easy", "just_right", "too_hard"] | None = None


class ActivityResponse(BaseModel):
    resource_id: str
    status: str
    rating: int | None
    difficulty_feedback: str | None
    adapted: bool
    revision: dict | None
    path_version: int | None


class RecommendationResponse(BaseModel):
    skill_id: str | None
    items: list[dict]
    weights: dict[str, float]


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------


class AssessmentStartRequest(BaseModel):
    skill_id: str = Field(min_length=1, max_length=64)


class AssessmentQuestionOut(BaseModel):
    question_id: str
    skill_id: str
    topic: str
    difficulty: int
    difficulty_label: str
    prompt: str
    options: list[str]
    index: int
    total: int


class AssessmentStartResponse(BaseModel):
    assessment_id: str
    skill_id: str
    skill_name: str
    question: AssessmentQuestionOut


class AssessmentAnswerRequest(BaseModel):
    question_id: str = Field(min_length=1, max_length=64)
    selected_index: int = Field(ge=0, le=9)


class AssessmentAnswerResponse(BaseModel):
    feedback: dict
    next_question: AssessmentQuestionOut | None
    completed: bool
    result: dict | None
    adaptation: dict | None


class AssessmentSummaryOut(BaseModel):
    id: str
    skill_id: str
    skill_name: str
    status: str
    score: float | None
    estimated_proficiency: float | None
    weak_topics: list[str]
    strong_topics: list[str]
    completed_at: str | None


# ---------------------------------------------------------------------------
# Feedback / assistant
# ---------------------------------------------------------------------------


class FeedbackRequest(BaseModel):
    kind: Literal[
        "already_known",
        "too_easy",
        "too_hard",
        "not_interested",
        "availability_change",
        "goal_change",
    ]
    skill_id: str | None = Field(default=None, max_length=64)
    value: float | None = Field(default=None, ge=0, le=200)
    note: str = Field(default="", max_length=500)


class AdaptationResponse(BaseModel):
    headline: str
    path_version: int
    revision: dict | None
    summary: dict


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class AssistantResponse(BaseModel):
    reply: str
    action: dict | None
    adapted: bool
    revision: dict | None
    ai_source: Literal["llm", "deterministic"]
    suggestions: list[str]


class ChatMessageOut(BaseModel):
    role: str
    content: str
    actions: list[dict]
    created_at: str


# ---------------------------------------------------------------------------
# Job descriptions
# ---------------------------------------------------------------------------


class JobAnalyzeRequest(BaseModel):
    text: str = Field(min_length=40, max_length=20000)
    title: str | None = Field(default=None, max_length=200)


class JobAnalyzeResponse(BaseModel):
    job_id: str
    title: str
    seniority: str
    ai_source: Literal["llm", "deterministic"]
    matched: list[dict]
    unmatched_terms: list[str]
    satisfied: list[dict]
    missing: list[dict]
    partial: list[dict]
    readiness: float
    roadmap_preview: list[dict]
    estimated_weeks: int
    is_active_goal: bool


class JobAdoptResponse(BaseModel):
    headline: str
    path_version: int
    revision: dict | None
    summary: dict


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


class DashboardResponse(BaseModel):
    learner: LearnerOut
    goal_title: str
    goal_coverage: float
    summary: dict
    current_phase: dict | None
    next_action: dict | None
    phases: list[dict]
    skills: list[dict]
    recently_improved: list[dict]
    stats: dict
    latest_revision: dict | None
    priority_gaps: list[dict]
