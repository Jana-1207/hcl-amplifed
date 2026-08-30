/**
 * The roadmap: prerequisite-ordered phases, what was deliberately skipped,
 * and the full revision history showing how the plan has changed.
 */

import { useState } from "react";
import { api, useApi } from "../api/client";
import type { Explanation, Phase } from "../api/types";
import { AssessmentRunner } from "../components/AssessmentRunner";
import { ResourceCard } from "../components/ResourceCard";
import { SkillMeter } from "../components/SkillMeter";
import {
  IconAlert,
  IconCheck,
  IconChevronDown,
  IconClock,
  IconInfo,
  IconLayers,
  IconTarget,
} from "../components/icons";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  LoadingCard,
  PageHeader,
  ProgressBar,
  Skeleton,
  StatTile,
  Tabs,
} from "../components/ui";
import { useAppState } from "../state/AppState";

export function Roadmap() {
  const { learnerId, revision, notifyAdaptation } = useAppState();
  const id = learnerId!;
  const path = useApi(() => api.path(id), [id, revision]);
  const revisions = useApi(() => api.revisions(id), [id, revision]);
  const [tab, setTab] = useState<"phases" | "history">("phases");
  const [open, setOpen] = useState<string | null>(null);
  const [assessment, setAssessment] = useState<{ skillId: string; skillName: string } | null>(null);
  const [explanation, setExplanation] = useState<{ skill: string; data: Explanation } | null>(null);
  const [busySkill, setBusySkill] = useState<string | null>(null);

  if (path.loading && !path.data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-56" />
        <LoadingCard lines={3} />
        <LoadingCard lines={6} />
      </div>
    );
  }
  if (path.error || !path.data) {
    return <ErrorState message={path.error ?? "Roadmap unavailable"} onRetry={path.reload} />;
  }

  const { summary, phases, skipped } = path.data;
  const currentId = phases.find((phase) => phase.status === "current")?.id ?? phases[0]?.id ?? null;
  const expanded = open ?? currentId;

  async function markKnown(skillId: string, skillName: string) {
    setBusySkill(skillId);
    try {
      const result = await api.feedback(id, {
        kind: "already_known",
        skill_id: skillId,
        value: 80,
        note: `Marked ${skillName} as already known from the roadmap`,
      });
      notifyAdaptation(result.headline, result.revision);
    } catch (error) {
      notifyAdaptation(error instanceof Error ? error.message : "Could not apply that");
    } finally {
      setBusySkill(null);
    }
  }

  async function showWhy(skillId: string, skillName: string) {
    try {
      const data = await api.explain(id, skillId);
      setExplanation({ skill: skillName, data });
    } catch (error) {
      notifyAdaptation(error instanceof Error ? error.message : "Could not load the explanation");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Personalised roadmap"
        title={`Your path to ${path.data.goal_title}`}
        description="Ordered so nothing appears before its prerequisites. Anything you already meet the target for is left out entirely."
        action={
          <Tabs
            value={tab}
            onChange={setTab}
            tabs={[
              { id: "phases", label: "Phases", count: phases.length },
              { id: "history", label: "Changes", count: revisions.data?.length ?? 0 },
            ]}
          />
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile label="Phases" value={summary.phase_count} hint={`${summary.skill_count} skills`} />
        <StatTile
          label="Estimated effort"
          value={`${summary.total_hours}h`}
          hint={`${summary.total_weeks} weeks at ${summary.weekly_hours}h/week`}
        />
        <StatTile
          label="Goal coverage"
          value={`${summary.goal_coverage}%`}
          tone="brand"
          hint="Weighted by skill importance"
        />
        <StatTile
          label="Skipped"
          value={summary.skipped_count}
          hint="Skills you already meet the target for"
        />
      </div>

      {tab === "history" ? (
        <RevisionHistory
          loading={revisions.loading}
          error={revisions.error}
          items={revisions.data ?? []}
          onRetry={revisions.reload}
        />
      ) : (
        <>
          {skipped.length ? (
            <Card className="border-emerald-200 bg-emerald-50/50 p-4">
              <p className="flex items-center gap-2 text-sm font-semibold text-emerald-900">
                <IconCheck className="h-4 w-4" />
                Not teaching you these again ({skipped.length})
              </p>
              <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
                {skipped.map((item) => (
                  <li key={item.skill_id} className="text-sm text-emerald-900/85">
                    {item.reason}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          {phases.length ? (
            <ol className="space-y-3">
              {phases.map((phase) => (
                <PhaseCard
                  key={phase.id}
                  phase={phase}
                  learnerId={id}
                  expanded={expanded === phase.id}
                  onToggle={() => setOpen(expanded === phase.id ? "" : phase.id)}
                  onAssess={(skillId, skillName) => setAssessment({ skillId, skillName })}
                  onMarkKnown={markKnown}
                  onWhy={showWhy}
                  busySkill={busySkill}
                  onChanged={path.reload}
                />
              ))}
            </ol>
          ) : (
            <EmptyState
              title="Nothing left to schedule"
              description="You already meet the target proficiency for every skill this goal requires."
              icon={<IconLayers className="h-5 w-5" />}
            />
          )}
        </>
      )}

      {assessment ? (
        <AssessmentRunner
          open
          learnerId={id}
          skillId={assessment.skillId}
          skillName={assessment.skillName}
          onClose={() => setAssessment(null)}
          onCompleted={path.reload}
        />
      ) : null}

      {explanation ? (
        <ExplanationDialog
          skill={explanation.skill}
          data={explanation.data}
          onClose={() => setExplanation(null)}
        />
      ) : null}
    </div>
  );
}

function PhaseCard({
  phase,
  learnerId,
  expanded,
  onToggle,
  onAssess,
  onMarkKnown,
  onWhy,
  busySkill,
  onChanged,
}: {
  phase: Phase;
  learnerId: string;
  expanded: boolean;
  onToggle: () => void;
  onAssess: (skillId: string, skillName: string) => void;
  onMarkKnown: (skillId: string, skillName: string) => void;
  onWhy: (skillId: string, skillName: string) => void;
  busySkill: string | null;
  onChanged: () => void;
}) {
  const statusTone =
    phase.status === "completed" ? "emerald" : phase.status === "current" ? "brand" : "neutral";
  const statusLabel =
    phase.status === "completed" ? "Completed" : phase.status === "current" ? "In progress" : "Upcoming";

  return (
    <Card
      as="li"
      className={`overflow-hidden ${phase.status === "current" ? "border-brand-300" : ""}`}
    >
      <button
        onClick={onToggle}
        className="flex w-full items-start gap-4 px-5 py-4 text-left transition-colors hover:bg-slate-50"
        aria-expanded={expanded}
      >
        <span
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-sm font-semibold ${
            phase.status === "completed"
              ? "bg-emerald-100 text-emerald-700"
              : phase.status === "current"
                ? "bg-brand-700 text-white"
                : "bg-slate-100 text-slate-600"
          }`}
        >
          {phase.status === "completed" ? <IconCheck className="h-4 w-4" /> : phase.order}
        </span>

        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-slate-900">{phase.title}</span>
            <Badge tone={statusTone}>{statusLabel}</Badge>
            {phase.is_revision ? <Badge tone="amber">Revision inserted</Badge> : null}
          </span>
          <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
            <span>{phase.theme}</span>
            <span>·</span>
            <span className="inline-flex items-center gap-1">
              <IconClock className="h-3 w-3" />
              Weeks {phase.start_week}-{phase.end_week} · {phase.estimated_hours}h
            </span>
            {phase.total_items ? (
              <>
                <span>·</span>
                <span className="tabular">
                  {phase.completed_items}/{phase.total_items} done
                </span>
              </>
            ) : null}
          </span>
          {phase.total_items ? (
            <ProgressBar value={phase.progress} height="h-1" className="mt-2 max-w-xs" />
          ) : null}
        </span>

        <IconChevronDown
          className={`mt-1 h-4 w-4 shrink-0 text-slate-400 transition-transform ${
            expanded ? "rotate-180" : ""
          }`}
        />
      </button>

      {expanded ? (
        <div className="animate-in border-t border-slate-200 bg-slate-50/60 px-5 py-5">
          <div className="rounded-lg border border-slate-200 bg-white px-4 py-3">
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <IconInfo className="h-3.5 w-3.5" />
              Why this phase, now
            </p>
            <ul className="mt-2 space-y-1">
              {phase.explanation.bullets.map((bullet, index) => (
                <li key={index} className="flex gap-2 text-sm text-slate-700">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand-600" />
                  {bullet}
                </li>
              ))}
            </ul>
          </div>

          {phase.skills.length ? (
            <div className="mt-5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Skills in this phase
              </h3>
              <div className="mt-2 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white px-4">
                {phase.skills.map((skill) => (
                  <div key={skill.skill_id}>
                    <SkillMeter
                      name={skill.name}
                      current={skill.current}
                      target={skill.target}
                      status={skill.status}
                      isRevision={skill.is_revision}
                      compact
                    />
                    {skill.blockers.length ? (
                      <p className="mb-2 flex items-center gap-1.5 text-xs text-amber-700">
                        <IconAlert className="h-3 w-3" />
                        Blocked by {skill.blockers.map((blocker) => blocker.name).join(", ")}
                      </p>
                    ) : null}
                    <div className="flex flex-wrap gap-1.5 pb-3">
                      <Button size="sm" variant="ghost" onClick={() => onWhy(skill.skill_id, skill.name)}>
                        Why this?
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => onAssess(skill.skill_id, skill.name)}>
                        Test me
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={busySkill === skill.skill_id}
                        onClick={() => onMarkKnown(skill.skill_id, skill.name)}
                      >
                        I already know this
                      </Button>
                      {skill.unlocks.length ? (
                        <span className="ml-auto self-center text-xs text-slate-400">
                          Unlocks {skill.unlocks.slice(0, 2).join(", ")}
                        </span>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          {phase.resources.length ? (
            <div className="mt-5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Recommended resources
              </h3>
              <div className="mt-2 space-y-2.5">
                {phase.resources.map((resource) => (
                  <ResourceCard
                    key={resource.resource_id}
                    resource={resource}
                    learnerId={learnerId}
                    onChanged={onChanged}
                    dense
                  />
                ))}
              </div>
            </div>
          ) : null}

          {phase.practice || phase.project ? (
            <div className="mt-5 grid gap-2.5 lg:grid-cols-2">
              {phase.practice ? (
                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Practice
                  </h3>
                  <ResourceCard
                    resource={phase.practice}
                    learnerId={learnerId}
                    onChanged={onChanged}
                    dense
                  />
                </div>
              ) : null}
              {phase.project ? (
                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Project
                  </h3>
                  <ResourceCard
                    resource={phase.project}
                    learnerId={learnerId}
                    onChanged={onChanged}
                    dense
                  />
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
            {phase.assessment ? (
              <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Phase assessment
                </p>
                <p className="mt-1 text-sm text-slate-700">
                  Short adaptive check on {phase.assessment.skill_name}.
                </p>
                <Button
                  size="sm"
                  variant="primary"
                  className="mt-2.5"
                  onClick={() =>
                    onAssess(phase.assessment!.skill_id, phase.assessment!.skill_name)
                  }
                >
                  Start assessment
                </Button>
              </div>
            ) : null}
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
              <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <IconTarget className="h-3.5 w-3.5" />
                Milestone
              </p>
              <p className="mt-1 text-sm text-slate-700">{phase.milestone}</p>
            </div>
          </div>
        </div>
      ) : null}
    </Card>
  );
}

function RevisionHistory({
  loading,
  error,
  items,
  onRetry,
}: {
  loading: boolean;
  error: string | null;
  items: import("../api/types").Revision[];
  onRetry: () => void;
}) {
  if (loading) return <LoadingCard lines={5} />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (!items.length) {
    return (
      <EmptyState
        title="No changes yet"
        description="Complete a resource, take an assessment or tell the assistant what you already know - every change to your plan is recorded here with its reason."
      />
    );
  }
  return (
    <Card>
      <CardHeader
        title="How your roadmap has changed"
        subtitle="Every adaptation, what triggered it, and what moved"
      />
      <ol className="divide-y divide-slate-100">
        {items.map((item) => (
          <li key={item.id} className="px-5 py-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="brand">v{item.to_version}</Badge>
              <Badge tone="neutral">{item.trigger.replace(/_/g, " ")}</Badge>
              <span className="text-xs text-slate-400">{formatWhen(item.created_at)}</span>
            </div>
            <p className="mt-2 text-sm font-medium text-slate-900">{item.headline}</p>
            {item.changes.length ? (
              <ul className="mt-2 space-y-1">
                {item.changes.map((change, index) => (
                  <li key={index} className="flex gap-2 text-sm text-slate-600">
                    <span
                      className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${
                        change.kind === "added"
                          ? "bg-emerald-500"
                          : change.kind === "removed"
                            ? "bg-rose-500"
                            : change.kind === "reordered"
                              ? "bg-amber-500"
                              : "bg-slate-400"
                      }`}
                    />
                    {change.detail}
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        ))}
      </ol>
    </Card>
  );
}

function ExplanationDialog({
  skill,
  data,
  onClose,
}: {
  skill: string;
  data: Explanation;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/25 p-4">
      <Card className="animate-in w-full max-w-lg p-5 shadow-lg">
        <h2 className="text-sm font-semibold text-slate-900">{data.headline || `Why ${skill}?`}</h2>
        <ul className="mt-3 space-y-2">
          {data.bullets.map((bullet, index) => (
            <li key={index} className="flex gap-2 text-sm leading-relaxed text-slate-700">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand-600" />
              {bullet}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-400">
          Generated from your profile and the skill graph - not from model recall.
        </p>
        <div className="mt-4 flex justify-end">
          <Button variant="primary" onClick={onClose}>
            Got it
          </Button>
        </div>
      </Card>
    </div>
  );
}

function formatWhen(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}
