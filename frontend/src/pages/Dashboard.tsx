/**
 * Dashboard: goal progress, the single next best action, skill development,
 * and whatever the system most recently changed about the plan.
 */

import { useState } from "react";
import { Link } from "react-router-dom";
import { api, useApi } from "../api/client";
import type { NextAction } from "../api/types";
import { AssessmentRunner } from "../components/AssessmentRunner";
import {
  IconArrowRight,
  IconCheck,
  IconClock,
  IconExternal,
  IconLayers,
  IconPlay,
  IconRefresh,
  IconTarget,
} from "../components/icons";
import { SkillMeter } from "../components/SkillMeter";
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
  ProgressRing,
  Skeleton,
  StatTile,
} from "../components/ui";
import { useAppState } from "../state/AppState";

export function Dashboard() {
  const { learnerId, revision } = useAppState();
  const id = learnerId!;
  const { data, loading, error, reload } = useApi(() => api.dashboard(id), [id, revision]);
  const [assessment, setAssessment] = useState<{ skillId: string; skillName: string } | null>(null);

  if (loading && !data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-24 rounded-xl" />
          ))}
        </div>
        <LoadingCard lines={4} />
        <LoadingCard lines={5} />
      </div>
    );
  }

  if (error || !data) {
    return <ErrorState message={error ?? "Dashboard unavailable"} onRetry={reload} />;
  }

  const { summary, stats, next_action: next, current_phase: phase } = data;
  const behindSchedule = summary.target_weeks > 0 && summary.total_weeks > summary.target_weeks;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Overall progress"
        title={`${data.learner.name}, here is where you stand`}
        description={
          <>
            Working towards <span className="font-medium text-slate-900">{data.goal_title}</span> at{" "}
            {summary.weekly_hours} hours per week. Roadmap version {stats.path_version}.
          </>
        }
        action={
          <Button onClick={reload} size="sm">
            <IconRefresh className="h-3.5 w-3.5" />
            Refresh
          </Button>
        }
      />

      {data.latest_revision && data.latest_revision.trigger !== "initial" ? (
        <Card className="border-brand-200 bg-brand-50/60 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">
                Latest adaptation · v{data.latest_revision.to_version}
              </p>
              <p className="mt-1 text-sm font-medium text-slate-900">
                {data.latest_revision.headline}
              </p>
              {data.latest_revision.changes.length ? (
                <ul className="mt-2 space-y-1">
                  {data.latest_revision.changes.slice(0, 3).map((change, index) => (
                    <li key={index} className="flex gap-2 text-sm text-slate-700">
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand-600" />
                      {change.detail}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
            <Link
              to="/roadmap"
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-brand-300 bg-white px-3 py-1.5 text-xs font-medium text-brand-800 transition-colors hover:bg-brand-50"
            >
              See the roadmap
              <IconArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </Card>
      ) : null}

      {/* Goal + stats */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="flex min-w-0 flex-wrap items-center gap-5 p-5">
          <ProgressRing value={data.goal_coverage} sublabel="of goal" />
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-900">Goal coverage</p>
            <p className="mt-1 text-sm leading-relaxed text-slate-600">
              Weighted against the {stats.skills_tracked} skills {data.goal_title} requires.{" "}
              {stats.skills_mastered} already meet target.
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Badge tone={behindSchedule ? "amber" : "emerald"}>
                {behindSchedule
                  ? `${summary.total_weeks} wks vs ${summary.target_weeks} target`
                  : "On schedule"}
              </Badge>
              <span className="text-xs text-slate-500">
                Est. finish {formatDate(summary.estimated_completion)}
              </span>
            </div>
            {behindSchedule && summary.required_weekly_hours ? (
              <p className="mt-2 text-xs text-amber-800">
                Hitting your {summary.target_weeks}-week target needs about{" "}
                {summary.required_weekly_hours}h/week - or tell the assistant what you already
                know to shorten the path.
              </p>
            ) : null}
          </div>
        </Card>

        <div className="grid min-w-0 gap-4 sm:grid-cols-2 lg:col-span-2">
          <StatTile
            label="Roadmap progress"
            value={`${stats.completion_pct}%`}
            hint={`${stats.items_completed} of ${stats.items_total} items complete`}
          />
          <StatTile
            label="Time invested"
            value={`${stats.hours_invested}h`}
            hint={`${stats.resources_completed} resources completed`}
          />
          <StatTile
            label="Assessments"
            value={stats.assessments_taken}
            hint="Measured, not self-reported"
          />
          <StatTile
            label="Current phase"
            value={phase ? `${phase.order}/${summary.phase_count}` : "-"}
            hint={phase?.title ?? "Roadmap complete"}
          />
        </div>
      </div>

      {/* Next best action */}
      <NextActionCard
        next={next}
        learnerId={id}
        onDone={() => {
          reload();
        }}
        onAssess={(skillId, skillName) => setAssessment({ skillId, skillName })}
      />

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Current phase */}
        <div className="min-w-0 lg:col-span-3">
          <Card>
            <CardHeader
              title={phase ? `Current phase: ${phase.title}` : "Roadmap"}
              subtitle={
                phase
                  ? `${phase.theme} · weeks ${phase.start_week}-${phase.end_week} · ${phase.estimated_hours}h`
                  : undefined
              }
              action={
                <Link
                  to="/roadmap"
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-700 hover:text-brand-900"
                >
                  Full roadmap <IconArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
            {phase ? (
              <div className="p-5">
                <div className="mb-4 flex items-center gap-3">
                  <ProgressBar value={phase.progress} className="flex-1" />
                  <span className="tabular text-xs text-slate-500">
                    {phase.completed_items}/{phase.total_items}
                  </span>
                </div>
                <div className="divide-y divide-slate-100">
                  {phase.skills.map((skill) => (
                    <SkillMeter
                      key={skill.skill_id}
                      name={skill.name}
                      current={skill.current}
                      target={skill.target}
                      status={skill.status}
                      isRevision={skill.is_revision}
                      compact
                    />
                  ))}
                </div>
                <p className="mt-4 flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2.5 text-sm text-slate-600">
                  <IconTarget className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <span>
                    <span className="font-medium text-slate-800">Milestone:</span> {phase.milestone}
                  </span>
                </p>
              </div>
            ) : (
              <div className="p-5">
                <EmptyState
                  title="Nothing scheduled"
                  description="Every required skill already meets its target. Take an assessment to verify, or switch to a job description to raise the bar."
                  icon={<IconLayers className="h-5 w-5" />}
                />
              </div>
            )}
          </Card>
        </div>

        {/* Skill development */}
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <Card>
            <CardHeader
              title="Priority gaps"
              subtitle="Ranked by size, goal weight and what they unlock"
              action={
                <Link
                  to="/skills"
                  className="text-xs font-medium text-brand-700 hover:text-brand-900"
                >
                  All skills
                </Link>
              }
            />
            <div className="divide-y divide-slate-100 px-5">
              {data.priority_gaps.slice(0, 5).map((gap) => (
                <SkillMeter
                  key={gap.skill_id}
                  name={gap.name}
                  current={gap.current}
                  target={gap.target}
                  status={gap.status}
                  compact
                  right={
                    gap.unlock_count ? (
                      <span className="hidden text-xs text-slate-400 sm:inline">
                        unlocks {gap.unlock_count}
                      </span>
                    ) : undefined
                  }
                />
              ))}
              {!data.priority_gaps.length ? (
                <p className="py-6 text-center text-sm text-slate-500">No open gaps.</p>
              ) : null}
            </div>
          </Card>

          <Card>
            <CardHeader title="Recently improved" subtitle="Backed by evidence, not self-report" />
            <div className="p-5">
              {data.recently_improved.length ? (
                <ul className="space-y-3">
                  {data.recently_improved.map((item) => (
                    <li key={item.skill_id} className="flex items-center justify-between gap-3">
                      <span className="flex min-w-0 items-center gap-2">
                        <IconCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                        <span className="truncate text-sm text-slate-700">{item.name}</span>
                      </span>
                      <span className="tabular shrink-0 text-sm font-medium text-slate-900">
                        {Math.round(item.estimated)}%
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">
                  Complete a resource or take an assessment and measured gains will appear here.
                </p>
              )}
            </div>
          </Card>
        </div>
      </div>

      {/* Phase timeline */}
      <Card>
        <CardHeader
          title="Phase timeline"
          subtitle={`${summary.phase_count} phases · ${summary.total_hours} hours · ${summary.total_weeks} weeks at ${summary.weekly_hours}h/week`}
        />
        <div className="overflow-x-auto p-5">
          <ol className="flex min-w-max gap-2">
            {data.phases.map((item) => (
              <li key={item.id} className="w-44 shrink-0">
                <div
                  className={`h-1.5 rounded-full ${
                    item.status === "completed"
                      ? "bg-emerald-500"
                      : item.status === "current"
                        ? "bg-brand-600"
                        : "bg-slate-200"
                  }`}
                />
                <p className="mt-2 text-xs font-medium text-slate-500">
                  Weeks {item.start_week}-{item.end_week}
                </p>
                <p className="mt-0.5 line-clamp-2 text-sm font-medium text-slate-900">
                  {item.title}
                </p>
                {item.is_revision ? (
                  <Badge tone="amber" className="mt-1">
                    Revision
                  </Badge>
                ) : null}
              </li>
            ))}
          </ol>
        </div>
      </Card>

      {assessment ? (
        <AssessmentRunner
          open
          learnerId={id}
          skillId={assessment.skillId}
          skillName={assessment.skillName}
          onClose={() => setAssessment(null)}
          onCompleted={reload}
        />
      ) : null}
    </div>
  );
}

function NextActionCard({
  next,
  learnerId,
  onDone,
  onAssess,
}: {
  next: NextAction | null;
  learnerId: string;
  onDone: () => void;
  onAssess: (skillId: string, skillName: string) => void;
}) {
  const { notifyAdaptation } = useAppState();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!next) {
    return (
      <Card className="p-5">
        <EmptyState
          title="No action queued"
          description="Your roadmap has no outstanding items right now."
        />
      </Card>
    );
  }

  async function mark(status: "in_progress" | "completed") {
    if (!next?.resource_id) return;
    setBusy(status);
    setError(null);
    try {
      const result = await api.updateActivity(learnerId, {
        resource_id: next.resource_id,
        status,
      });
      if (result.adapted && result.revision) {
        notifyAdaptation(result.revision.headline, result.revision);
      }
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save that");
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card className="border-slate-300 p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-brand-700">
            Next best action
          </p>
          <h2 className="mt-1.5 text-lg font-semibold text-slate-900">{next.title}</h2>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <IconClock className="h-3.5 w-3.5" />
              About {next.minutes} minutes
            </span>
            <span>·</span>
            <span>{next.provider}</span>
            <span>·</span>
            <span>{next.phase_title}</span>
          </p>

          <div className="mt-3 rounded-lg bg-slate-50 px-3.5 py-3">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Why this</p>
            <ul className="mt-1.5 space-y-1">
              {next.reasons.map((reason, index) => (
                <li key={index} className="flex gap-2 text-sm text-slate-700">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand-600" />
                  {reason}
                </li>
              ))}
              {next.blocker_note ? (
                <li className="flex gap-2 text-sm text-amber-800">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-500" />
                  {next.blocker_note}
                </li>
              ) : null}
            </ul>
          </div>
          {error ? <p className="mt-2 text-xs text-rose-600">{error}</p> : null}
        </div>

        <div className="flex w-full flex-col gap-2 sm:w-48">
          {next.url ? (
            <a
              href={next.url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-700 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-800"
              onClick={() => void mark("in_progress")}
            >
              <IconExternal className="h-3.5 w-3.5" />
              Open and start
            </a>
          ) : next.resource_id ? (
            <Button variant="primary" onClick={() => mark("in_progress")} loading={busy === "in_progress"}>
              <IconPlay className="h-3 w-3" />
              Start
            </Button>
          ) : null}

          {next.resource_id ? (
            <Button onClick={() => mark("completed")} loading={busy === "completed"}>
              <IconCheck className="h-3.5 w-3.5" />
              Mark complete
            </Button>
          ) : null}

          <Button onClick={() => onAssess(next.skill_id, next.skill_name)}>
            Test me on {shorten(next.skill_name)}
          </Button>
        </div>
      </div>
    </Card>
  );
}

function shorten(value: string, max = 18): string {
  const clean = value.split(" (")[0];
  return clean.length > max ? `${clean.slice(0, max - 1)}...` : clean;
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}
