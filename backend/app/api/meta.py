"""Service metadata and read-only catalog endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai.llm import get_llm
from ..config import get_settings
from ..database import get_db
from ..engine.skill_graph import get_skill_graph
from ..models import Question, Resource, ResourceSkill, Role, RoleSkill, Skill
from ..schemas import MetaResponse

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    skills = db.scalar(select(func.count(Skill.id)))
    return {"status": "ok", "database": "connected", "skills": skills or 0}


@router.get("/meta", response_model=MetaResponse)
def meta(db: Session = Depends(get_db)):
    settings = get_settings()
    roles = db.scalars(select(Role).order_by(Role.title)).all()
    return MetaResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        ai=get_llm().status(),
        catalog={
            "skills": db.scalar(select(func.count(Skill.id))) or 0,
            "roles": len(roles),
            "resources": db.scalar(select(func.count(Resource.id))) or 0,
            "questions": db.scalar(select(func.count(Question.id))) or 0,
        },
        roles=[{"id": r.id, "title": r.title, "description": r.description} for r in roles],
    )


@router.get("/catalog/skills")
def catalog_skills(db: Session = Depends(get_db)):
    graph = get_skill_graph(db)
    return [
        {
            "id": node.id,
            "name": node.name,
            "category": node.category,
            "description": node.description,
            "difficulty": node.difficulty,
            "estimated_hours": node.estimated_hours,
            "topics": node.topics,
            "prerequisites": graph.prereqs_of(node.id),
            "unlocks": sorted(graph.dependents.get(node.id, [])),
            "depth": graph.depth(node.id),
        }
        for node in sorted(graph.nodes.values(), key=lambda n: (n.category, n.name))
    ]


@router.get("/catalog/roles/{role_id}")
def catalog_role(role_id: str, db: Session = Depends(get_db)):
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Unknown role")
    graph = get_skill_graph(db)
    rows = db.scalars(select(RoleSkill).where(RoleSkill.role_id == role_id)).all()
    return {
        "id": role.id,
        "title": role.title,
        "description": role.description,
        "skills": sorted(
            [
                {
                    "skill_id": row.skill_id,
                    "name": graph.name(row.skill_id),
                    "category": (graph.get(row.skill_id).category if row.skill_id in graph else ""),
                    "target_proficiency": row.target_proficiency,
                    "importance": row.importance,
                }
                for row in rows
            ],
            key=lambda s: (-s["importance"], s["name"]),
        ),
    }


@router.get("/catalog/resources")
def catalog_resources(
    db: Session = Depends(get_db),
    skill_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=60, ge=1, le=200),
):
    stmt = select(Resource)
    if skill_id:
        stmt = stmt.join(ResourceSkill, ResourceSkill.resource_id == Resource.id).where(
            ResourceSkill.skill_id == skill_id
        )
    rows = db.scalars(stmt.limit(limit)).all()
    graph = get_skill_graph(db)
    return [
        {
            "id": row.id,
            "title": row.title,
            "description": row.description,
            "type": row.type,
            "provider": row.provider,
            "url": row.url,
            "difficulty": row.difficulty,
            "minutes": row.minutes,
            "learning_format": row.learning_format,
            "cost": row.cost,
            "provenance": row.provenance,
            "is_remediation": row.is_remediation,
            "skills": [
                {"skill_id": link.skill_id, "name": graph.name(link.skill_id), "coverage": link.coverage}
                for link in row.skills
            ],
        }
        for row in rows
    ]
