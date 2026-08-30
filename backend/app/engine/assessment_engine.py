"""Adaptive skill assessment.

Difficulty walks with performance:

    easy -> correct -> medium -> correct -> hard -> incorrect -> estimate

Six questions is enough to separate "I read about it" from "I can use it"
without turning onboarding into an exam. The output is not just a score: it is
a proficiency estimate plus per-topic strengths and weaknesses, which is what
the adaptation loop needs to insert the right remediation.
"""

from __future__ import annotations

import logging
import random
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Assessment, AssessmentAnswer, Question, Skill, utcnow
from .learner_model import get_or_create_skill_row

logger = logging.getLogger(__name__)

DIFFICULTY_WEIGHTS = {1: 1.0, 2: 1.5, 3: 2.0}
DIFFICULTY_LABELS = {1: "easy", 2: "medium", 3: "hard"}
MIN_QUESTIONS = 4
DEFAULT_MAX_QUESTIONS = 6


class AssessmentError(Exception):
    """Raised for invalid assessment state transitions."""


def _starting_difficulty(estimated: float) -> int:
    if estimated < 25:
        return 1
    if estimated < 70:
        return 2
    return 3


def _pick_question(
    db: Session, skill_id: str, difficulty: int, served: list[str]
) -> Question | None:
    """Nearest-difficulty unserved question for this skill."""
    for candidate_difficulty in _difficulty_search_order(difficulty):
        stmt = select(Question).where(
            Question.skill_id == skill_id,
            Question.difficulty == candidate_difficulty,
        )
        if served:
            stmt = stmt.where(Question.id.notin_(served))
        options = db.scalars(stmt).all()
        if options:
            return random.choice(options)
    return None


def _difficulty_search_order(target: int) -> list[int]:
    order = [target]
    for offset in (1, 2):
        for candidate in (target - offset, target + offset):
            if 1 <= candidate <= 3 and candidate not in order:
                order.append(candidate)
    return order


def question_payload(question: Question, index: int, total: int) -> dict:
    return {
        "question_id": question.id,
        "skill_id": question.skill_id,
        "topic": question.topic,
        "difficulty": question.difficulty,
        "difficulty_label": DIFFICULTY_LABELS[question.difficulty],
        "prompt": question.prompt,
        "options": list(question.options or []),
        "index": index,
        "total": total,
    }


def has_questions(db: Session, skill_id: str) -> bool:
    return db.scalar(select(Question.id).where(Question.skill_id == skill_id).limit(1)) is not None


def start_assessment(db: Session, learner, skill_id: str) -> tuple[Assessment, dict]:
    skill = db.get(Skill, skill_id)
    if skill is None:
        raise AssessmentError(f"Unknown skill: {skill_id}")
    if not has_questions(db, skill_id):
        raise AssessmentError(f"No assessment items available for {skill.name}")

    row = get_or_create_skill_row(db, learner.id, skill_id)
    difficulty = _starting_difficulty(row.estimated)

    assessment = Assessment(
        id=f"asm-{uuid.uuid4().hex[:12]}",
        learner_id=learner.id,
        skill_id=skill_id,
        status="in_progress",
        served_question_ids=[],
        current_difficulty=difficulty,
        max_questions=DEFAULT_MAX_QUESTIONS,
    )
    db.add(assessment)
    db.flush()

    question = _pick_question(db, skill_id, difficulty, [])
    if question is None:
        raise AssessmentError(f"No assessment items available for {skill.name}")
    assessment.served_question_ids = [question.id]
    db.flush()
    return assessment, question_payload(question, 1, assessment.max_questions)


def _should_stop(assessment: Assessment, answers: list[AssessmentAnswer]) -> bool:
    count = len(answers)
    if count >= assessment.max_questions:
        return True
    if count < MIN_QUESTIONS:
        return False
    recent = answers[-MIN_QUESTIONS:]
    # Clear mastery: consistently correct at the top difficulty.
    if all(a.is_correct and a.difficulty >= 3 for a in recent):
        return True
    # Clear struggle: nothing correct at all.
    if all(not a.is_correct for a in answers):
        return True
    return False


def submit_answer(
    db: Session, assessment: Assessment, question_id: str, selected_index: int
) -> dict:
    if assessment.status != "in_progress":
        raise AssessmentError("This assessment is already complete")
    if question_id not in (assessment.served_question_ids or []):
        raise AssessmentError("That question was not served for this assessment")
    if any(a.question_id == question_id for a in assessment.answers):
        raise AssessmentError("That question has already been answered")

    question = db.get(Question, question_id)
    if question is None:
        raise AssessmentError("Unknown question")

    is_correct = int(selected_index) == int(question.answer_index)
    answer = AssessmentAnswer(
        assessment_id=assessment.id,
        question_id=question.id,
        topic=question.topic,
        difficulty=question.difficulty,
        selected_index=int(selected_index),
        is_correct=is_correct,
    )
    db.add(answer)
    db.flush()
    db.refresh(assessment)

    answers = sorted(assessment.answers, key=lambda a: (a.answered_at, a.id))

    # Adapt difficulty for the next item.
    if is_correct:
        assessment.current_difficulty = min(3, assessment.current_difficulty + 1)
    else:
        assessment.current_difficulty = max(1, assessment.current_difficulty - 1)

    feedback = {
        "question_id": question.id,
        "correct": is_correct,
        "correct_index": question.answer_index,
        "explanation": question.explanation,
    }

    if _should_stop(assessment, answers):
        result = finalize(db, assessment)
        return {"feedback": feedback, "next_question": None, "completed": True, "result": result}

    served = list(assessment.served_question_ids or [])
    nxt = _pick_question(db, assessment.skill_id, assessment.current_difficulty, served)
    if nxt is None:
        result = finalize(db, assessment)
        return {"feedback": feedback, "next_question": None, "completed": True, "result": result}

    served.append(nxt.id)
    assessment.served_question_ids = served
    db.flush()
    return {
        "feedback": feedback,
        "next_question": question_payload(nxt, len(served), assessment.max_questions),
        "completed": False,
        "result": None,
    }


def recommended_action(proficiency: float) -> tuple[str, str]:
    """What the learner should do next, given a measured proficiency."""
    if proficiency < 40:
        return "revise", "Insert focused revision on the weak areas before moving forward."
    if proficiency < 70:
        return "practice", "Add targeted practice on the weak topics, then re-assess."
    return "advance", "Solid enough to move on to the next phase."


def _weighted_accuracy(answers: list[AssessmentAnswer]) -> float:
    total = sum(DIFFICULTY_WEIGHTS[a.difficulty] for a in answers)
    correct = sum(DIFFICULTY_WEIGHTS[a.difficulty] for a in answers if a.is_correct)
    return correct / total if total else 0.0


def finalize(db: Session, assessment: Assessment) -> dict:
    answers = sorted(assessment.answers, key=lambda a: (a.answered_at, a.id))
    if not answers:
        raise AssessmentError("Cannot finalise an assessment with no answers")

    weighted_accuracy = _weighted_accuracy(answers)

    correct_difficulties = [a.difficulty for a in answers if a.is_correct]
    ceiling = max(correct_difficulties) if correct_difficulties else 0

    # 60% how much you got right (difficulty-weighted), 40% how hard you can go.
    proficiency = 100.0 * (0.6 * weighted_accuracy + 0.4 * (ceiling / 3.0))
    if ceiling == 0:
        proficiency = min(proficiency, 15.0)
    proficiency = round(max(0.0, min(100.0, proficiency)), 1)

    raw_score = round(100.0 * sum(1 for a in answers if a.is_correct) / len(answers), 1)

    per_topic: dict[str, list[bool]] = {}
    for a in answers:
        per_topic.setdefault(a.topic, []).append(a.is_correct)
    weak = [t for t, results in per_topic.items() if sum(results) / len(results) < 0.5]
    strong = [t for t, results in per_topic.items() if all(results)]

    action, action_text = recommended_action(proficiency)

    assessment.status = "completed"
    assessment.score = raw_score
    assessment.estimated_proficiency = proficiency
    assessment.weak_topics = weak
    assessment.strong_topics = strong
    assessment.recommended_action = action_text
    assessment.completed_at = utcnow()
    db.flush()

    return {
        "assessment_id": assessment.id,
        "skill_id": assessment.skill_id,
        "score": raw_score,
        "weighted_accuracy": round(weighted_accuracy * 100, 1),
        "estimated_proficiency": proficiency,
        "question_count": len(answers),
        "highest_difficulty_passed": ceiling,
        "weak_topics": weak,
        "strong_topics": strong,
        "recommended_action": action,
        "recommended_action_text": action_text,
        "answers": [
            {
                "question_id": a.question_id,
                "topic": a.topic,
                "difficulty": a.difficulty,
                "correct": a.is_correct,
            }
            for a in answers
        ],
    }


def assessment_result(db: Session, assessment: Assessment) -> dict:
    """Read back a completed assessment without changing any state."""
    answers = sorted(assessment.answers, key=lambda a: (a.answered_at, a.id))
    proficiency = assessment.estimated_proficiency or 0.0
    action, action_text = recommended_action(proficiency)
    return {
        "assessment_id": assessment.id,
        "skill_id": assessment.skill_id,
        "score": assessment.score or 0.0,
        "weighted_accuracy": round(_weighted_accuracy(answers) * 100, 1),
        "estimated_proficiency": proficiency,
        "question_count": len(answers),
        "highest_difficulty_passed": max(
            [a.difficulty for a in answers if a.is_correct], default=0
        ),
        "weak_topics": list(assessment.weak_topics or []),
        "strong_topics": list(assessment.strong_topics or []),
        "recommended_action": action,
        "recommended_action_text": assessment.recommended_action or action_text,
        "answers": [
            {
                "question_id": a.question_id,
                "topic": a.topic,
                "difficulty": a.difficulty,
                "correct": a.is_correct,
            }
            for a in answers
        ],
    }
