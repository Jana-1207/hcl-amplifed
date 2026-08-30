"""Job-description mode.

Paste a real posting; the system reads it into catalog skill ids, compares it
against the learner model, and generates a job-specific roadmap. Adopting the
job makes it the learner's active goal, so every other surface - dashboard,
assistant, assessments, adaptation - retargets onto it.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..ai.jd_parser import parse_job_description, to_extracted_skills
from ..database import get_db
from ..engine.adaptation import job_requirements, regenerate_path, remediation_skills
from ..engine.gap_analysis import analyze_gaps, expand_with_prerequisites
from ..engine.learner_model import proficiency_map, recompute_estimates, skill_rows
from ..engine.path_planner import build_path
from ..engine.skill_graph import get_skill_graph
from ..models import JobTarget, Learner
from ..schemas import JobAdoptResponse, JobAnalyzeRequest, JobAnalyzeResponse
from .deps import get_learner, iso, serialize_revision

logger = logging.getLogger(__name__)
router = APIRouter(tags=["jobs"])


def _analysis_payload(db: Session, learner: Learner, job: JobTarget) -> dict:
    graph = get_skill_graph(db)
    recompute_estimates(db, learner.id, graph)
    requirements = job_requirements(job)
    if not requirements:
        raise HTTPException(
            status_code=422,
            detail="No recognisable skills were found in that posting",
        )

    proficiency = proficiency_map(db, learner.id, graph)
    rows = skill_rows(db, learner.id)
    confidence = {sid: row.confidence for sid, row in rows.items()}
    expanded = expand_with_prerequisites(requirements, graph)
    report = analyze_gaps(expanded, proficiency, graph, confidence)
    by_id = report.by_id()

    evidence_by_skill = {
        entry["skill_id"]: entry.get("evidence", "") for entry in job.extracted_skills or []
    }

    matched = []
    for skill_id, requirement in requirements.items():
        item = by_id.get(skill_id)
        if item is None:
            continue
        matched.append(
            {
                "skill_id": skill_id,
                "name": item.name,
                "category": item.category,
                "importance": requirement.importance,
                "target": item.target,
                "current": item.current,
                "gap": item.gap,
                "status": item.status,
                "evidence": evidence_by_skill.get(skill_id, ""),
                "blockers": item.blockers,
            }
        )
    matched.sort(key=lambda m: (-m["importance"], -m["gap"]))

    satisfied = [m for m in matched if m["status"] == "mastered"]
    partial = [m for m in matched if m["status"] in {"on_track", "weak"}]
    missing = [m for m in matched if m["status"] == "missing"]

    # Weighted readiness against the job's own requirement set.
    weighted_have = sum(min(m["current"], m["target"]) * m["importance"] for m in matched)
    weighted_need = sum(m["target"] * m["importance"] for m in matched)
    readiness = round(100.0 * weighted_have / weighted_need, 1) if weighted_need else 0.0

    setattr(learner, "_goal_title", job.title or "this role")
    preview = build_path(
        db,
        learner,
        requirements,
        graph,
        remediation_skills=remediation_skills(db, learner),
        include_capstone=False,
    )

    prefs = learner.preferences or {}
    return {
        "job_id": job.id,
        "title": job.title or "Pasted job description",
        "seniority": "",
        "matched": matched,
        "unmatched_terms": list(job.unmatched_terms or []),
        "satisfied": satisfied,
        "partial": partial,
        "missing": missing,
        "readiness": readiness,
        "roadmap_preview": preview["phases"],
        "estimated_weeks": preview["summary"].get("total_weeks", 0),
        "is_active_goal": prefs.get("active_job_target_id") == job.id,
    }


@router.post("/api/learners/{learner_id}/jobs", response_model=JobAnalyzeResponse)
def analyze_job(
    payload: JobAnalyzeRequest,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    graph = get_skill_graph(db)
    parsed, info = parse_job_description(db, graph, payload.text)
    entries = to_extracted_skills(graph, parsed)
    if not entries:
        raise HTTPException(
            status_code=422,
            detail="No recognisable skills were found in that posting",
        )

    job = JobTarget(
        id=f"job-{uuid.uuid4().hex[:12]}",
        learner_id=learner.id,
        title=(payload.title or parsed.title or "Pasted job description")[:200],
        company=parsed.company[:200],
        raw_text=payload.text,
        extracted_skills=entries,
        unmatched_terms=list(parsed.unmatched_terms),
        extraction_source="llm" if info.used_llm else "deterministic",
    )
    db.add(job)
    db.flush()

    analysis = _analysis_payload(db, learner, job)
    db.commit()
    analysis["seniority"] = parsed.seniority
    analysis["ai_source"] = "llm" if info.used_llm else "deterministic"
    return JobAnalyzeResponse(**analysis)


@router.get("/api/learners/{learner_id}/jobs")
def list_jobs(learner: Learner = Depends(get_learner), db: Session = Depends(get_db)):
    rows = (
        db.query(JobTarget)
        .filter(JobTarget.learner_id == learner.id)
        .order_by(JobTarget.created_at.desc())
        .limit(20)
        .all()
    )
    active = (learner.preferences or {}).get("active_job_target_id")
    return [
        {
            "id": row.id,
            "title": row.title,
            "company": row.company,
            "skill_count": len(row.extracted_skills or []),
            "extraction_source": row.extraction_source,
            "created_at": iso(row.created_at),
            "is_active_goal": row.id == active,
        }
        for row in rows
    ]


@router.get("/api/learners/{learner_id}/jobs/{job_id}", response_model=JobAnalyzeResponse)
def get_job(
    job_id: str,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    job = db.get(JobTarget, job_id)
    if job is None or job.learner_id != learner.id:
        raise HTTPException(status_code=404, detail="Unknown job target")
    analysis = _analysis_payload(db, learner, job)
    db.commit()
    analysis["seniority"] = ""
    analysis["ai_source"] = job.extraction_source if job.extraction_source in {"llm", "deterministic"} else "deterministic"
    return JobAnalyzeResponse(**analysis)


@router.post("/api/learners/{learner_id}/jobs/{job_id}/adopt", response_model=JobAdoptResponse)
def adopt_job(
    job_id: str,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    job = db.get(JobTarget, job_id)
    if job is None or job.learner_id != learner.id:
        raise HTTPException(status_code=404, detail="Unknown job target")

    prefs = dict(learner.preferences or {})
    prefs["active_job_target_id"] = job.id
    learner.preferences = prefs
    db.flush()

    path, revision, _ = regenerate_path(
        db,
        learner,
        trigger="goal_change",
        headline=f"Roadmap retargeted at {job.title}.",
        extra_changes=[
            {
                "kind": "goal",
                "skill_id": None,
                "name": None,
                "detail": f"Goal switched to the requirements of {job.title}.",
            }
        ],
        force=True,
    )
    return JobAdoptResponse(
        headline=f"Roadmap retargeted at {job.title}.",
        path_version=path.version,
        revision=serialize_revision(revision),
        summary=path.summary or {},
    )


@router.delete("/api/learners/{learner_id}/jobs/{job_id}/adopt", response_model=JobAdoptResponse)
def release_job(
    job_id: str,
    learner: Learner = Depends(get_learner),
    db: Session = Depends(get_db),
):
    prefs = dict(learner.preferences or {})
    if prefs.get("active_job_target_id") != job_id:
        raise HTTPException(status_code=409, detail="That job is not the active goal")
    prefs.pop("active_job_target_id", None)
    learner.preferences = prefs
    db.flush()

    path, revision, _ = regenerate_path(
        db,
        learner,
        trigger="goal_change",
        headline="Roadmap returned to your original career goal.",
        force=True,
    )
    return JobAdoptResponse(
        headline="Roadmap returned to your original career goal.",
        path_version=path.version,
        revision=serialize_revision(revision),
        summary=path.summary or {},
    )
