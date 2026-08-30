/**
 * Adaptive assessment runner.
 *
 * Difficulty is chosen server-side from the answers so far; this component
 * just renders whatever question comes back and shows the resulting
 * proficiency estimate plus any roadmap change the result triggered.
 */

import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AssessmentAdaptation, AssessmentQuestion, AssessmentResult } from "../api/types";
import { useAppState } from "../state/AppState";
import { IconAlert, IconCheck, IconClose } from "./icons";
import { Badge, Button, ErrorState, Modal, ProgressBar, Spinner } from "./ui";

interface Props {
  open: boolean;
  learnerId: string;
  skillId: string;
  skillName: string;
  onClose: () => void;
  onCompleted?: () => void;
}

const DIFFICULTY_TONE = { easy: "emerald", medium: "brand", hard: "amber" } as const;

export function AssessmentRunner({
  open,
  learnerId,
  skillId,
  skillName,
  onClose,
  onCompleted,
}: Props) {
  const { notifyAdaptation } = useAppState();
  const [assessmentId, setAssessmentId] = useState<string | null>(null);
  const [question, setQuestion] = useState<AssessmentQuestion | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<{ correct: boolean; correct_index: number; explanation: string } | null>(null);
  const [pendingNext, setPendingNext] = useState<AssessmentQuestion | null>(null);
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [adaptation, setAdaptation] = useState<AssessmentAdaptation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answered, setAnswered] = useState(0);

  const reset = useCallback(() => {
    setAssessmentId(null);
    setQuestion(null);
    setSelected(null);
    setFeedback(null);
    setPendingNext(null);
    setResult(null);
    setAdaptation(null);
    setError(null);
    setAnswered(0);
  }, []);

  const start = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const started = await api.startAssessment(learnerId, skillId);
      setAssessmentId(started.assessment_id);
      setQuestion(started.question);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the assessment");
    } finally {
      setLoading(false);
    }
  }, [learnerId, skillId]);

  useEffect(() => {
    if (!open) return;
    reset();
    void start();
  }, [open, start, reset]);

  async function submit() {
    if (!assessmentId || !question || selected === null) return;
    setLoading(true);
    setError(null);
    try {
      const response = await api.answerAssessment(assessmentId, question.question_id, selected);
      setFeedback(response.feedback);
      setAnswered((count) => count + 1);
      if (response.completed) {
        setResult(response.result);
        setAdaptation(response.adaptation);
        if (response.adaptation) {
          notifyAdaptation(response.adaptation.headline, response.adaptation.revision);
        }
        onCompleted?.();
      } else {
        setPendingNext(response.next_question);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit that answer");
    } finally {
      setLoading(false);
    }
  }

  function advance() {
    setQuestion(pendingNext);
    setPendingNext(null);
    setFeedback(null);
    setSelected(null);
  }

  const progress = question ? ((question.index - 1) / question.total) * 100 : result ? 100 : 0;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Skill check: ${skillName}`}
      footer={
        result ? (
          <Button variant="primary" onClick={onClose}>
            Back to my roadmap
          </Button>
        ) : feedback && pendingNext ? (
          <Button variant="primary" onClick={advance}>
            Next question
          </Button>
        ) : (
          <>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={submit}
              disabled={selected === null || !!feedback}
              loading={loading && !!question}
            >
              Submit answer
            </Button>
          </>
        )
      }
    >
      {error ? (
        <ErrorState message={error} onRetry={start} title="Assessment unavailable" />
      ) : result ? (
        <ResultView result={result} adaptation={adaptation} skillName={skillName} />
      ) : question ? (
        <div>
          <div className="mb-4">
            <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
              <span>
                Question {question.index} of up to {question.total}
              </span>
              <span className="flex items-center gap-2">
                <Badge tone={DIFFICULTY_TONE[question.difficulty_label as keyof typeof DIFFICULTY_TONE] ?? "neutral"}>
                  {question.difficulty_label}
                </Badge>
                <span>{question.topic}</span>
              </span>
            </div>
            <ProgressBar value={progress} height="h-1.5" />
          </div>

          <p className="whitespace-pre-wrap text-sm font-medium leading-relaxed text-slate-900">
            {question.prompt}
          </p>

          <div className="mt-4 space-y-2">
            {question.options.map((option, index) => {
              const isSelected = selected === index;
              const isCorrect = feedback && index === feedback.correct_index;
              const isWrongPick = feedback && isSelected && !feedback.correct;
              return (
                <button
                  key={index}
                  onClick={() => !feedback && setSelected(index)}
                  disabled={!!feedback}
                  className={`flex w-full items-start gap-3 rounded-lg border px-3.5 py-2.5 text-left text-sm transition-colors ${
                    isCorrect
                      ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                      : isWrongPick
                        ? "border-rose-300 bg-rose-50 text-rose-900"
                        : isSelected
                          ? "border-brand-600 bg-brand-50 text-slate-900"
                          : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
                  } ${feedback ? "cursor-default" : ""}`}
                >
                  <span
                    className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold ${
                      isCorrect
                        ? "border-emerald-500 bg-emerald-500 text-white"
                        : isWrongPick
                          ? "border-rose-500 bg-rose-500 text-white"
                          : isSelected
                            ? "border-brand-600 bg-brand-600 text-white"
                            : "border-slate-300 text-slate-500"
                    }`}
                  >
                    {isCorrect ? (
                      <IconCheck className="h-3 w-3" />
                    ) : isWrongPick ? (
                      <IconClose className="h-3 w-3" />
                    ) : (
                      String.fromCharCode(65 + index)
                    )}
                  </span>
                  <span className="leading-relaxed">{option}</span>
                </button>
              );
            })}
          </div>

          {feedback ? (
            <div
              className={`animate-in mt-4 rounded-lg border px-3.5 py-3 text-sm ${
                feedback.correct
                  ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              <p className="font-medium">{feedback.correct ? "Correct" : "Not quite"}</p>
              <p className="mt-1 leading-relaxed">{feedback.explanation}</p>
            </div>
          ) : null}
        </div>
      ) : (
        <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
          <Spinner /> Preparing {answered ? "the next question" : "your assessment"}...
        </div>
      )}
    </Modal>
  );
}

function ResultView({
  result,
  adaptation,
  skillName,
}: {
  result: AssessmentResult;
  adaptation: AssessmentAdaptation | null;
  skillName: string;
}) {
  const tone =
    result.estimated_proficiency >= 70
      ? "emerald"
      : result.estimated_proficiency >= 40
        ? "amber"
        : "rose";
  return (
    <div className="animate-in">
      <div className="flex flex-wrap items-center gap-6 rounded-xl border border-slate-200 bg-slate-50 px-4 py-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Score</p>
          <p className="tabular mt-1 text-2xl font-semibold text-slate-900">{Math.round(result.score)}%</p>
          <p className="text-xs text-slate-500">{result.question_count} questions</p>
        </div>
        <div className="h-10 w-px bg-slate-200" />
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Estimated proficiency
          </p>
          <p className="tabular mt-1 text-2xl font-semibold text-slate-900">
            {Math.round(result.estimated_proficiency)}%
          </p>
          <p className="text-xs text-slate-500">
            {skillName} · hardest level passed: {result.highest_difficulty_passed || "none"}
          </p>
        </div>
        <div className="ml-auto">
          <Badge tone={tone}>{result.recommended_action_text}</Badge>
        </div>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Strong areas</p>
          {result.strong_topics.length ? (
            <ul className="mt-2 space-y-1">
              {result.strong_topics.map((topic) => (
                <li key={topic} className="flex items-center gap-2 text-sm text-slate-700">
                  <IconCheck className="h-3.5 w-3.5 text-emerald-600" />
                  {topic}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-sm text-slate-500">None identified in this run.</p>
          )}
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Weak areas</p>
          {result.weak_topics.length ? (
            <ul className="mt-2 space-y-1">
              {result.weak_topics.map((topic) => (
                <li key={topic} className="flex items-center gap-2 text-sm text-slate-700">
                  <IconAlert className="h-3.5 w-3.5 text-amber-600" />
                  {topic}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-sm text-slate-500">Nothing flagged - solid across the board.</p>
          )}
        </div>
      </div>

      {adaptation ? (
        <div className="mt-5 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3.5">
          <p className="text-sm font-semibold text-brand-900">Your roadmap was updated</p>
          <p className="mt-1 text-sm text-brand-900/90">{adaptation.headline}</p>
          {adaptation.revision?.changes?.length ? (
            <ul className="mt-2.5 space-y-1">
              {adaptation.revision.changes.slice(0, 5).map((change, index) => (
                <li key={index} className="flex gap-2 text-sm text-brand-900/80">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand-600" />
                  {change.detail}
                </li>
              ))}
            </ul>
          ) : null}
          <p className="mt-2.5 text-xs text-brand-800">
            Roadmap version {adaptation.path_version} · {adaptation.summary.total_weeks} weeks
            remaining at your current pace
          </p>
        </div>
      ) : null}
    </div>
  );
}
