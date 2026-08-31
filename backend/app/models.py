"""SQLAlchemy ORM models.

Two families of tables live here:

* **Catalog** (Skill, Role, Resource, Question, ...) - the curated knowledge
  base. Seeded once, read constantly. This is what makes the system
  deterministic: prerequisites and resource metadata come from the database,
  not from LLM recall.
* **Learner** (Learner, LearnerSkill, Assessment, LearningPath, ...) -
  per-user state that the adaptive loop reads and writes.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    """Naive UTC timestamp.

    SQLite (and a plain `DateTime` column) cannot round-trip tzinfo, so mixing
    aware and naive values breaks comparisons. Everything is stored as naive
    UTC and marked as UTC on the way out of the API.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# Catalog: skill graph
# ---------------------------------------------------------------------------


class Skill(Base):
    """A node in the skill knowledge graph."""

    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # 1 = beginner .. 5 = expert
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    estimated_hours: Mapped[float] = mapped_column(Float, nullable=False, default=8.0)
    # Sub-topics used to build assessments and to localise weaknesses.
    assessment_topics: Mapped[list] = mapped_column(JSON, default=list)
    aliases: Mapped[list] = mapped_column(JSON, default=list)

    prerequisites: Mapped[list["SkillPrerequisite"]] = relationship(
        back_populates="skill",
        foreign_keys="SkillPrerequisite.skill_id",
        cascade="all, delete-orphan",
    )


class SkillPrerequisite(Base):
    """Directed edge: skill_id requires prerequisite_id."""

    __tablename__ = "skill_prerequisites"
    __table_args__ = (UniqueConstraint("skill_id", "prerequisite_id", name="uq_skill_prereq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    prerequisite_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    # How strictly the prerequisite gates the skill (1.0 = hard blocker).
    strength: Mapped[float] = mapped_column(Float, default=1.0)

    skill: Mapped[Skill] = relationship(back_populates="prerequisites", foreign_keys=[skill_id])


class SkillRelation(Base):
    """Undirected "related skill" edge, used for semantic neighbourhood hints."""

    __tablename__ = "skill_relations"
    __table_args__ = (UniqueConstraint("skill_id", "related_id", name="uq_skill_relation"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    related_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))


class Role(Base):
    """A target role a learner can aim for (the goal side of the gap)."""

    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class RoleSkill(Base):
    """Skill requirement for a role: how good you need to be, and how much it matters."""

    __tablename__ = "role_skills"
    __table_args__ = (UniqueConstraint("role_id", "skill_id", name="uq_role_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"))
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    target_proficiency: Mapped[int] = mapped_column(Integer, default=70)
    importance: Mapped[float] = mapped_column(Float, default=0.6)  # 0..1


# ---------------------------------------------------------------------------
# Catalog: resources and questions
# ---------------------------------------------------------------------------


class Resource(Base):
    """A learning resource: course, video, article, docs, project, or practice set."""

    __tablename__ = "resources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # course | video | article | documentation | tutorial | project | practice | book
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(500), default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=2)  # 1..5
    minutes: Mapped[int] = mapped_column(Integer, default=60)
    # video | reading | interactive | project | mixed
    learning_format: Mapped[str] = mapped_column(String(32), default="mixed")
    cost: Mapped[str] = mapped_column(String(16), default="free")  # free | paid | freemium
    quality: Mapped[float] = mapped_column(Float, default=0.8)  # 0..1 editorial score
    # "curated_public" = real, externally published resource with a working URL.
    # "platform" = practice/project content authored inside this platform.
    provenance: Mapped[str] = mapped_column(String(32), default="curated_public")
    # Marks short, targeted revision content used by the adaptive remediation loop.
    is_remediation: Mapped[bool] = mapped_column(Boolean, default=False)

    skills: Mapped[list["ResourceSkill"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )


class ResourceSkill(Base):
    """How much of a given skill a resource actually covers."""

    __tablename__ = "resource_skills"
    __table_args__ = (UniqueConstraint("resource_id", "skill_id", name="uq_resource_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resource_id: Mapped[str] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"))
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    coverage: Mapped[float] = mapped_column(Float, default=0.6)  # 0..1
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True)

    resource: Mapped[Resource] = relationship(back_populates="skills")


class Question(Base):
    """A single multiple-choice item in the adaptive assessment bank."""

    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, default=2)  # 1 easy, 2 medium, 3 hard
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list] = mapped_column(JSON, default=list)
    answer_index: Mapped[int] = mapped_column(Integer, default=0)
    explanation: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(32), default="bank")  # bank | generated


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------


class User(Base, TimestampMixin):
    """An account. `username` is the login handle, matched case-insensitively."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    # PBKDF2 digest only - the password itself is never stored.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AuthSession(Base):
    """A signed-in session. Only the token's SHA-256 digest is persisted."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="sessions")


# ---------------------------------------------------------------------------
# Learner state
# ---------------------------------------------------------------------------


class Learner(Base, TimestampMixin):
    __tablename__ = "learners"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Nullable so the column can be added to an existing database; every
    # learner created through the API is owned by the account that made it.
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), default="Learner")
    goal_text: Mapped[str] = mapped_column(Text, default="")
    goal_summary: Mapped[str] = mapped_column(Text, default="")
    target_role_id: Mapped[str | None] = mapped_column(
        ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    # beginner | intermediate | advanced
    experience_level: Mapped[str] = mapped_column(String(32), default="beginner")
    weekly_hours: Mapped[float] = mapped_column(Float, default=6.0)
    target_weeks: Mapped[int] = mapped_column(Integer, default=16)
    interests: Mapped[list] = mapped_column(JSON, default=list)
    # {"formats": [...], "style": "...", "pace": "..."}
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    # Raw onboarding transcript, kept as evidence for the profile.
    onboarding_transcript: Mapped[list] = mapped_column(JSON, default=list)
    profile_source: Mapped[str] = mapped_column(String(32), default="deterministic")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    skills: Mapped[list["LearnerSkill"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )


class LearnerSkill(Base, TimestampMixin):
    """The learner model for one skill.

    Three proficiency channels are tracked separately so the system can always
    explain where a number came from:

    * self_reported - what the learner told us during onboarding.
    * assessed      - measured by an adaptive assessment.
    * estimated     - the blended system belief actually used for planning.
    """

    __tablename__ = "learner_skills"
    __table_args__ = (UniqueConstraint("learner_id", "skill_id", name="uq_learner_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))

    self_reported: Mapped[float | None] = mapped_column(Float, nullable=True)
    assessed: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.3)  # 0..1
    # List of {"type": ..., "detail": ..., "at": iso8601}
    evidence: Mapped[list] = mapped_column(JSON, default=list)

    learner: Mapped[Learner] = relationship(back_populates="skills")


class Assessment(Base, TimestampMixin):
    __tablename__ = "assessments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(24), default="in_progress")
    # Ordered list of question ids already served.
    served_question_ids: Mapped[list] = mapped_column(JSON, default=list)
    current_difficulty: Mapped[int] = mapped_column(Integer, default=2)
    max_questions: Mapped[int] = mapped_column(Integer, default=6)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_proficiency: Mapped[float | None] = mapped_column(Float, nullable=True)
    weak_topics: Mapped[list] = mapped_column(JSON, default=list)
    strong_topics: Mapped[list] = mapped_column(JSON, default=list)
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    answers: Mapped[list["AssessmentAnswer"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )


class AssessmentAnswer(Base):
    __tablename__ = "assessment_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"))
    question_id: Mapped[str] = mapped_column(String(64), nullable=False)
    topic: Mapped[str] = mapped_column(String(120), default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=2)
    selected_index: Mapped[int] = mapped_column(Integer, default=-1)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    assessment: Mapped[Assessment] = relationship(back_populates="answers")


class Activity(Base, TimestampMixin):
    """Learner interaction with a resource (started / completed / rated)."""

    __tablename__ = "activities"
    __table_args__ = (UniqueConstraint("learner_id", "resource_id", name="uq_learner_resource"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    resource_id: Mapped[str] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(24), default="not_started")
    minutes_spent: Mapped[int] = mapped_column(Integer, default=0)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1..5
    difficulty_feedback: Mapped[str | None] = mapped_column(String(24), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LearningPath(Base, TimestampMixin):
    """A generated roadmap. Regenerated (new version) whenever the model adapts."""

    __tablename__ = "learning_paths"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    goal_role_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Full serialised roadmap (phases -> skills -> resources/practice/project/assessment).
    phases: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    generated_reason: Mapped[str] = mapped_column(Text, default="initial")


class PathRevision(Base):
    """Audit trail explaining why the roadmap changed between versions."""

    __tablename__ = "path_revisions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    from_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    to_version: Mapped[int] = mapped_column(Integer, default=1)
    trigger: Mapped[str] = mapped_column(String(48), default="initial")
    headline: Mapped[str] = mapped_column(Text, default="")
    # [{"kind": "added"|"removed"|"reordered"|"expanded", "skill_id":..., "reason":...}]
    changes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FeedbackEvent(Base):
    """Every signal that can move the learner model, stored for explainability."""

    __tablename__ = "feedback_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    skill_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # Structured record of any plan mutation the assistant performed.
    actions: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class JobTarget(Base):
    """A pasted job description, parsed into skill requirements."""

    __tablename__ = "job_targets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200), default="")
    company: Mapped[str] = mapped_column(String(200), default="")
    raw_text: Mapped[str] = mapped_column(Text, default="")
    # [{"skill_id":..., "label":..., "importance":..., "matched_via":...}]
    extracted_skills: Mapped[list] = mapped_column(JSON, default=list)
    unmatched_terms: Mapped[list] = mapped_column(JSON, default=list)
    extraction_source: Mapped[str] = mapped_column(String(32), default="deterministic")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
