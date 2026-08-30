/**
 * A recommended resource, with the full scoring breakdown behind a "Why this?"
 * toggle. Every number shown here comes from the backend recommender - nothing
 * is computed or invented in the browser.
 */

import { useState } from "react";
import { api } from "../api/client";
import type { ScoredResource } from "../api/types";
import { useAppState } from "../state/AppState";
import { IconCheck, IconExternal, IconInfo, IconPlay, ResourceTypeIcon } from "./icons";
import { Badge, Button, Spinner } from "./ui";

const COMPONENT_LABELS: Record<string, string> = {
  skill_gap: "Skill gap",
  goal_relevance: "Goal relevance",
  prerequisite_fit: "Prerequisite fit",
  difficulty_fit: "Difficulty fit",
  preference_fit: "Format fit",
  time_fit: "Time fit",
};

const COMPONENT_MAX: Record<string, number> = {
  skill_gap: 30,
  goal_relevance: 20,
  prerequisite_fit: 15,
  difficulty_fit: 15,
  preference_fit: 10,
  time_fit: 10,
};

function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const hours = minutes / 60;
  return hours % 1 === 0 ? `${hours} hr` : `${hours.toFixed(1)} hr`;
}

export function ResourceCard({
  resource,
  learnerId,
  onChanged,
  dense,
}: {
  resource: ScoredResource;
  learnerId: string;
  onChanged?: () => void;
  dense?: boolean;
}) {
  const { notifyAdaptation } = useAppState();
  const [showWhy, setShowWhy] = useState(false);
  const [status, setStatus] = useState(resource.status);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isPlatform = resource.provenance === "platform";

  async function update(next: "in_progress" | "completed", extra: Record<string, unknown> = {}) {
    setBusy(next);
    setError(null);
    try {
      const result = await api.updateActivity(learnerId, {
        resource_id: resource.resource_id,
        status: next,
        ...extra,
      });
      setStatus(next);
      if (result.adapted && result.revision) {
        notifyAdaptation(result.revision.headline, result.revision);
      }
      onChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save that");
    } finally {
      setBusy(null);
    }
  }

  return (
    <article
      className={`rounded-xl border bg-white transition-colors ${
        status === "completed" ? "border-emerald-200 bg-emerald-50/40" : "border-slate-200"
      }`}
    >
      <div className={dense ? "p-3.5" : "p-4"}>
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 gap-3">
            <div
              className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                status === "completed"
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-slate-100 text-slate-600"
              }`}
            >
              {status === "completed" ? (
                <IconCheck className="h-4 w-4" />
              ) : (
                <ResourceTypeIcon type={resource.type} className="h-4 w-4" />
              )}
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-semibold leading-snug text-slate-900">
                {resource.title}
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                {resource.provider} · {formatDuration(resource.minutes)} · Level{" "}
                {resource.difficulty}/5
              </p>
              {!dense ? (
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                  {resource.description}
                </p>
              ) : null}
            </div>
          </div>
          <div className="tabular shrink-0 text-right">
            <div className="text-sm font-semibold text-slate-900">
              {Math.round(resource.score)}
            </div>
            <div className="text-[11px] text-slate-400">score</div>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <Badge tone="neutral">{resource.type}</Badge>
          <Badge tone="brand">{resource.primary_skill_name}</Badge>
          {resource.adjustments?.remediation ? (
            <Badge tone="amber">Targeted revision</Badge>
          ) : null}
          {isPlatform ? (
            <Badge tone="slate" className="font-normal">
              LearnPath activity
            </Badge>
          ) : null}
          {status === "in_progress" ? <Badge tone="amber">In progress</Badge> : null}
          {status === "completed" ? <Badge tone="emerald">Completed</Badge> : null}
        </div>

        <div className="mt-3.5 flex flex-wrap items-center gap-2">
          {status !== "completed" ? (
            <>
              {status !== "in_progress" ? (
                <Button size="sm" variant="primary" onClick={() => update("in_progress")} loading={busy === "in_progress"}>
                  <IconPlay className="h-3 w-3" />
                  Start
                </Button>
              ) : null}
              <Button size="sm" onClick={() => update("completed")} loading={busy === "completed"}>
                <IconCheck className="h-3.5 w-3.5" />
                Mark complete
              </Button>
            </>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700">
              <IconCheck className="h-3.5 w-3.5" /> Counted towards your profile
            </span>
          )}

          {resource.url ? (
            <a
              href={resource.url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              <IconExternal className="h-3.5 w-3.5" />
              Open resource
            </a>
          ) : null}

          <button
            onClick={() => setShowWhy((value) => !value)}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800"
            aria-expanded={showWhy}
          >
            <IconInfo className="h-3.5 w-3.5" />
            {showWhy ? "Hide reasoning" : "Why this?"}
          </button>
        </div>

        {error ? <p className="mt-2 text-xs text-rose-600">{error}</p> : null}
        {busy ? (
          <span className="sr-only">
            <Spinner /> Saving
          </span>
        ) : null}
      </div>

      {showWhy ? (
        <div className="animate-in border-t border-slate-200 bg-slate-50 px-4 py-3.5">
          <ul className="space-y-1.5">
            {resource.reasons.map((reason, index) => (
              <li key={index} className="flex gap-2 text-sm text-slate-700">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand-600" />
                {reason}
              </li>
            ))}
          </ul>
          <div className="mt-3 border-t border-slate-200 pt-3">
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">
              Score breakdown
            </p>
            <div className="grid gap-1.5 sm:grid-cols-2">
              {Object.entries(resource.components).map(([key, value]) => (
                <div key={key} className="flex items-center gap-2">
                  <span className="w-28 shrink-0 text-xs text-slate-600">
                    {COMPONENT_LABELS[key] ?? key}
                  </span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-1.5 rounded-full bg-brand-600"
                      style={{ width: `${(value / (COMPONENT_MAX[key] ?? 30)) * 100}%` }}
                    />
                  </div>
                  <span className="tabular w-12 shrink-0 text-right text-xs text-slate-500">
                    {value.toFixed(1)}
                  </span>
                </div>
              ))}
            </div>
            {Object.keys(resource.adjustments).length ? (
              <p className="mt-2.5 text-xs text-slate-500">
                Adjustments:{" "}
                {Object.entries(resource.adjustments)
                  .map(([key, value]) => `${key.replace(/_/g, " ")} ${value > 0 ? "+" : ""}${value}`)
                  .join(", ")}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </article>
  );
}
