/**
 * Typed API client.
 *
 * One thin fetch wrapper with structured errors, plus a `useApi` hook that
 * gives every screen consistent loading / error / retry behaviour.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type {
  ActivityResult,
  AuthResult,
  SessionInfo,
  Activity,
  AdaptationResult,
  AssessmentAnswerResult,
  AssessmentStart,
  AssessmentSummary,
  AssistantResponse,
  CatalogSkill,
  ChatMessage,
  Dashboard,
  Explanation,
  GapReport,
  JobAnalysis,
  JobSummary,
  LearnerSummary,
  LearningPath,
  Meta,
  OnboardingReply,
  OnboardingResult,
  Profile,
  Recommendations,
  Revision,
} from "./types";

const BASE = "";

/**
 * The bearer token for the signed-in session.
 *
 * Held here rather than passed through every call site: `api.*` are plain
 * functions, and threading a token through each one would add noise to every
 * screen for no benefit. AppState owns the value and pushes it in.
 */
let authToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setAuthToken(token: string | null): void {
  authToken = token;
}

/** Called when the server rejects our token, so the app can sign the user out. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { ...headers, ...((init?.headers as Record<string, string>) ?? {}) },
    });
  } catch {
    throw new ApiError(
      "Could not reach the API. Check that the backend is running on port 8000.",
      0,
    );
  }

  if (!response.ok) {
    // An invalid or expired session should drop the user back to sign-in
    // rather than showing an error on every screen.
    if (response.status === 401 && !path.startsWith("/api/auth/")) {
      onUnauthorized?.();
    }
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const get = <T,>(path: string) => request<T>(path);
const post = <T,>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) });
const del = <T,>(path: string) => request<T>(path, { method: "DELETE" });

export const api = {
  meta: () => get<Meta>("/api/meta"),

  signup: (name: string, password: string) =>
    post<AuthResult>("/api/auth/signup", { name, password }),
  login: (name: string, password: string) =>
    post<AuthResult>("/api/auth/login", { name, password }),
  session: () => get<SessionInfo>("/api/auth/me"),
  logout: () => post<{ ok: boolean }>("/api/auth/logout"),

  catalogSkills: () => get<CatalogSkill[]>("/api/catalog/skills"),
  learners: () => get<LearnerSummary[]>("/api/learners"),

  onboardingMessage: (messages: { role: string; content: string }[]) =>
    post<OnboardingReply>("/api/onboarding/message", { messages }),
  onboardingComplete: (payload: {
    messages: { role: string; content: string }[];
    name?: string | null;
    target_role_id?: string | null;
    weekly_hours?: number | null;
    target_weeks?: number | null;
    preferred_formats?: string[] | null;
  }) => post<OnboardingResult>("/api/onboarding/complete", payload),
  onboardingDemo: () => post<OnboardingResult>("/api/onboarding/demo"),

  profile: (id: string) => get<Profile>(`/api/learners/${id}`),
  gaps: (id: string) => get<GapReport>(`/api/learners/${id}/gaps`),
  path: (id: string) => get<LearningPath>(`/api/learners/${id}/path`),
  revisions: (id: string) => get<Revision[]>(`/api/learners/${id}/path/revisions`),
  dashboard: (id: string) => get<Dashboard>(`/api/learners/${id}/dashboard`),
  recommendations: (id: string, skillId?: string) =>
    get<Recommendations>(
      `/api/learners/${id}/recommendations${skillId ? `?skill_id=${encodeURIComponent(skillId)}` : ""}`,
    ),
  explain: (id: string, skillId: string) =>
    get<Explanation>(`/api/learners/${id}/explain/${encodeURIComponent(skillId)}`),

  activities: (id: string) => get<Activity[]>(`/api/learners/${id}/activities`),
  updateActivity: (
    id: string,
    payload: {
      resource_id: string;
      status: string;
      minutes_spent?: number;
      rating?: number;
      difficulty_feedback?: string;
    },
  ) => post<ActivityResult>(`/api/learners/${id}/activities`, payload),

  feedback: (
    id: string,
    payload: { kind: string; skill_id?: string | null; value?: number | null; note?: string },
  ) => post<AdaptationResult>(`/api/learners/${id}/feedback`, payload),

  startAssessment: (id: string, skillId: string) =>
    post<AssessmentStart>(`/api/learners/${id}/assessments`, { skill_id: skillId }),
  answerAssessment: (assessmentId: string, questionId: string, selectedIndex: number) =>
    post<AssessmentAnswerResult>(`/api/assessments/${assessmentId}/answer`, {
      question_id: questionId,
      selected_index: selectedIndex,
    }),
  assessments: (id: string) => get<AssessmentSummary[]>(`/api/learners/${id}/assessments`),

  chatHistory: (id: string) => get<ChatMessage[]>(`/api/learners/${id}/chat`),
  chat: (id: string, message: string) =>
    post<AssistantResponse>(`/api/learners/${id}/chat`, { message }),
  clearChat: (id: string) => del<{ deleted: number }>(`/api/learners/${id}/chat`),

  analyzeJob: (id: string, text: string, title?: string) =>
    post<JobAnalysis>(`/api/learners/${id}/jobs`, { text, title }),
  jobs: (id: string) => get<JobSummary[]>(`/api/learners/${id}/jobs`),
  job: (id: string, jobId: string) => get<JobAnalysis>(`/api/learners/${id}/jobs/${jobId}`),
  adoptJob: (id: string, jobId: string) =>
    post<AdaptationResult>(`/api/learners/${id}/jobs/${jobId}/adopt`),
  releaseJob: (id: string, jobId: string) =>
    del<AdaptationResult>(`/api/learners/${id}/jobs/${jobId}/adopt`),
};

export interface AsyncState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  /** HTTP status of the last failure, so callers can react to 404 vs 500. */
  errorStatus: number | null;
  reload: () => void;
  setData: (value: T) => void;
}

/** Run an async loader with loading/error state and a manual reload trigger. */
export function useApi<T>(loader: () => Promise<T>, deps: unknown[] = []): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [nonce, setNonce] = useState(0);
  const mounted = useRef(true);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setErrorStatus(null);
    loaderRef
      .current()
      .then((result) => {
        if (!cancelled && mounted.current) setData(result);
      })
      .catch((err: unknown) => {
        if (cancelled || !mounted.current) return;
        setError(err instanceof Error ? err.message : "Something went wrong");
        setErrorStatus(err instanceof ApiError ? err.status : null);
      })
      .finally(() => {
        if (!cancelled && mounted.current) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { data, loading, error, errorStatus, reload, setData };
}
