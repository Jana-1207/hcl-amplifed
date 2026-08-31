"""Idempotent catalog seeding.

Running this repeatedly is safe: rows are upserted by primary key, so editing
the source data files and restarting the API updates the catalog in place
without wiping learner state.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import Base, SessionLocal, engine
from ..migrations import ensure_schema
from ..models import (
    Question,
    Resource,
    ResourceSkill,
    Role,
    RoleSkill,
    Skill,
    SkillPrerequisite,
    SkillRelation,
)
from .questions import QUESTIONS
from .resources import RESOURCES
from .skills import ROLES, SKILLS

logger = logging.getLogger(__name__)


def create_all() -> None:
    Base.metadata.create_all(bind=engine)
    # create_all adds new tables but never new columns on existing ones.
    ensure_schema(engine)


def _seed_skills(db: Session) -> None:
    existing = {s.id: s for s in db.scalars(select(Skill)).all()}
    for data in SKILLS:
        skill = existing.get(data["id"])
        if skill is None:
            skill = Skill(id=data["id"])
            db.add(skill)
        skill.name = data["name"]
        skill.category = data["category"]
        skill.description = data["description"]
        skill.difficulty = data["difficulty"]
        skill.estimated_hours = float(data["hours"])
        skill.assessment_topics = list(data.get("topics", []))
        skill.aliases = list(data.get("aliases", []))
    db.flush()

    # Rebuild edges from scratch - they are small and fully derived from source.
    db.query(SkillPrerequisite).delete()
    db.query(SkillRelation).delete()
    valid_ids = {d["id"] for d in SKILLS}
    for data in SKILLS:
        for prereq in data.get("prerequisites", []):
            if prereq not in valid_ids:
                raise ValueError(f"Unknown prerequisite {prereq!r} on skill {data['id']!r}")
            db.add(SkillPrerequisite(skill_id=data["id"], prerequisite_id=prereq, strength=1.0))
        for related in data.get("related", []):
            if related in valid_ids:
                db.add(SkillRelation(skill_id=data["id"], related_id=related))
    db.flush()


def _seed_roles(db: Session) -> None:
    existing = {r.id: r for r in db.scalars(select(Role)).all()}
    valid_ids = {d["id"] for d in SKILLS}
    for data in ROLES:
        role = existing.get(data["id"])
        if role is None:
            role = Role(id=data["id"])
            db.add(role)
        role.title = data["title"]
        role.description = data["description"]
        role.aliases = list(data.get("aliases", []))
    db.flush()

    db.query(RoleSkill).delete()
    for data in ROLES:
        for skill_id, target, importance in data["skills"]:
            if skill_id not in valid_ids:
                raise ValueError(f"Unknown skill {skill_id!r} in role {data['id']!r}")
            db.add(
                RoleSkill(
                    role_id=data["id"],
                    skill_id=skill_id,
                    target_proficiency=int(target),
                    importance=float(importance),
                )
            )
    db.flush()


def _seed_resources(db: Session) -> None:
    existing = {r.id: r for r in db.scalars(select(Resource)).all()}
    valid_ids = {d["id"] for d in SKILLS}
    for data in RESOURCES:
        resource = existing.get(data["id"])
        if resource is None:
            resource = Resource(id=data["id"])
            db.add(resource)
        resource.title = data["title"]
        resource.description = data["description"]
        resource.type = data["type"]
        resource.provider = data["provider"]
        resource.url = data.get("url", "")
        resource.difficulty = data.get("difficulty", 2)
        resource.minutes = data.get("minutes", 60)
        resource.learning_format = data.get("format", "mixed")
        resource.cost = data.get("cost", "free")
        resource.quality = data.get("quality", 0.8)
        resource.provenance = data.get("provenance", "curated_public")
        resource.is_remediation = bool(data.get("is_remediation", False))
    db.flush()

    db.query(ResourceSkill).delete()
    for data in RESOURCES:
        for skill_id, coverage, is_primary in data["skills"]:
            if skill_id not in valid_ids:
                raise ValueError(f"Unknown skill {skill_id!r} on resource {data['id']!r}")
            db.add(
                ResourceSkill(
                    resource_id=data["id"],
                    skill_id=skill_id,
                    coverage=float(coverage),
                    is_primary=bool(is_primary),
                )
            )
    db.flush()


def _seed_questions(db: Session) -> None:
    valid_ids = {d["id"] for d in SKILLS}
    counters: dict[str, int] = {}
    seen: set[str] = set()
    existing = {q.id: q for q in db.scalars(select(Question)).all()}

    for skill_id, topic, difficulty, prompt, options, answer_index, explanation in QUESTIONS:
        if skill_id not in valid_ids:
            raise ValueError(f"Unknown skill {skill_id!r} in question bank")
        counters[skill_id] = counters.get(skill_id, 0) + 1
        qid = f"q-{skill_id}-{counters[skill_id]:02d}"
        seen.add(qid)
        question = existing.get(qid)
        if question is None:
            question = Question(id=qid)
            db.add(question)
        question.skill_id = skill_id
        question.topic = topic
        question.difficulty = difficulty
        question.prompt = prompt
        question.options = list(options)
        question.answer_index = answer_index
        question.explanation = explanation
        question.source = "bank"

    # Drop bank questions that were removed from the source file.
    for qid, question in existing.items():
        if question.source == "bank" and qid not in seen:
            db.delete(question)
    db.flush()


def seed_catalog(db: Session) -> dict[str, int]:
    """Populate every catalog table. Returns row counts for logging."""
    _seed_skills(db)
    _seed_roles(db)
    _seed_resources(db)
    _seed_questions(db)
    db.commit()
    counts = {
        "skills": db.query(Skill).count(),
        "roles": db.query(Role).count(),
        "resources": db.query(Resource).count(),
        "questions": db.query(Question).count(),
    }
    logger.info("Catalog seeded: %s", counts)
    return counts


def ensure_seeded() -> dict[str, int]:
    """Create tables and seed the catalog. Called on application startup."""
    create_all()
    db = SessionLocal()
    try:
        return seed_catalog(db)
    finally:
        db.close()


if __name__ == "__main__":  # pragma: no cover - manual invocation
    logging.basicConfig(level=logging.INFO)
    print(ensure_seeded())
