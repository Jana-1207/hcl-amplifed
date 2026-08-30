/**
 * Skills & gaps: the full learner model next to what the goal requires,
 * with drill-down into evidence, blockers, and the resources that close each gap.
 */

import { useMemo, useState } from "react";
import { api, useApi } from "../api/client";
import type { GapItem, ScoredResource, SkillState } from "../api/types";
import { AssessmentRunner } from "../components/AssessmentRunner";
import { ResourceCard } from "../components/ResourceCard";
import { SkillMeter } from "../components/SkillMeter";
import { IconAlert, IconCheck, IconTarget } from "../components/icons";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  LoadingCard,
  Modal,
  PageHeader,
  Skeleton,
  StatTile,
  Tabs,
} from "../components/ui";
import { useAppState } from "../state/AppState";

type Filter = "all" | "missing" | "weak" | "on_track" | "mastered";

const FILTER_LABELS: Record<Filter, string> = {
  all: "All",
  missing: "Not started",
  weak: "Needs work",
  on_track: "On track",
  mastered: "Meets target",
};

export function Skills() {
  const { learnerId, revision, notifyAdaptation } = useAppState();
  const id = learnerId!;
  const profile = useApi(() => api.profile(id), [id, revision]);
  const gaps = useApi(() => api.gaps(id), [id, revision]);
  const assessments = useApi(() => api.assessments(id), [id, revision]);
  const [filter, setFilter] = useState<Filter>("all");
  const [assessment, setAssessment] = useState<{ skillId: string; skillName: string } | null>(null);
  const [detail, setDetail] = useState<GapItem | null>(null);
  const [detailResources, setDetailResources] = useState<ScoredResource[] | null>(null);
  const [busySkill, setBusySkill] = useState<string | null>(null);

  const skillsById = useMemo(() => {
    const map = new Map<string, SkillState>();
    profile.data?.skills.forEach((skill) => map.set(skill.skill_id, skill));
    return map;
  }, [profile.data]);

  const items = useMemo(() => {
    const list = gaps.data?.items ?? [];
    return filter === "all" ? list : list.filter((item) => item.status === filter);
  }, [gaps.data, filter]);

  const counts = useMemo(() => {
    const list = gaps.data?.items ?? [];
    return {
      all: list.length,
      missing: list.filter((item) => item.status === "missing").length,
      weak: list.filter((item) => item.status === "weak").length,
      on_track: list.filter((item) => item.status === "on_track").length,
      mastered: list.filter((item) => item.status === "mastered").length,
    };
  }, [gaps.data]);

  async function openDetail(item: GapItem) {
    setDetail(item);
    setDetailResources(null);
    try {
      const result = await api.recommendations(id, item.skill_id);
      setDetailResources(result.items);
    } catch {
      setDetailResources([]);
    }
  }

  async function markKnown(skillId: string, skillName: string) {
    setBusySkill(skillId);
    try {
      const result = await api.feedback(id, {
        kind: "already_known",
        skill_id: skillId,
        value: 80,
        note: `Marked ${skillName} as already known`,
      });
      notifyAdaptation(result.headline, result.revision);
      setDetail(null);
    } catch (error) {
      notifyAdaptation(error instanceof Error ? error.message : "Could not apply that");
    } finally {
      setBusySkill(null);
    }
  }

  if (gaps.loading && !gaps.data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <LoadingCard lines={8} />
      </div>
    );
  }
  if (gaps.error || !gaps.data) {
    return <ErrorState message={gaps.error ?? "Skill data unavailable"} onRetry={gaps.reload} />;
  }

  const blocked = gaps.data.blocked;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Skill gap analysis"
        title="What you can do, and what the goal needs"
        description={`Every skill ${gaps.data.goal_title} requires, plus the prerequisites underneath them. Proficiency blends what you reported, what assessments measured, and what your completions imply.`}
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile
          label="Goal coverage"
          value={`${gaps.data.goal_coverage}%`}
          tone="brand"
          hint="Weighted by importance"
        />
        <StatTile label="Meets target" value={counts.mastered} hint={`of ${counts.all} skills`} />
        <StatTile label="Needs work" value={counts.weak + counts.missing} hint="Open gaps" />
        <StatTile
          label="Assessed"
          value={profile.data?.assessments_taken ?? 0}
          hint="Measured skills"
        />
      </div>

      {blocked.length ? (
        <Card className="border-amber-200 bg-amber-50/60 p-4">
          <p className="flex items-center gap-2 text-sm font-semibold text-amber-900">
            <IconAlert className="h-4 w-4" />
            Prerequisite blockers ({blocked.length})
          </p>
          <ul className="mt-2 space-y-1">
            {blocked.slice(0, 4).map((item) => (
              <li key={item.skill_id} className="text-sm text-amber-900/85">
                <span className="font-medium">{item.name}</span> is gated by{" "}
                {item.blockers.map((blocker) => `${blocker.name} (${Math.round(blocker.current)}%)`).join(", ")}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={filter}
          onChange={setFilter}
          tabs={(Object.keys(FILTER_LABELS) as Filter[]).map((key) => ({
            id: key,
            label: FILTER_LABELS[key],
            count: counts[key],
          }))}
        />
        <p className="text-xs text-slate-500">Open a skill for its evidence trail and resources</p>
      </div>

      <Card>
        {items.length ? (
          <div className="divide-y divide-slate-100 px-5">
            {items.map((item) => {
              const state = skillsById.get(item.skill_id);
              return (
                <SkillMeter
                  key={item.skill_id}
                  name={item.name}
                  category={item.category}
                  current={item.current}
                  target={item.target}
                  status={item.status}
                  selfReported={state?.self_reported ?? null}
                  assessed={state?.assessed ?? null}
                  confidence={state?.confidence}
                  evidence={state?.evidence ?? []}
                  right={
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => openDetail(item)}
                      title={`Open ${item.name}`}
                    >
                      Details
                    </Button>
                  }
                />
              );
            })}
          </div>
        ) : (
          <div className="p-5">
            <EmptyState
              title={`No skills in "${FILTER_LABELS[filter]}"`}
              description="Try another filter."
            />
          </div>
        )}
      </Card>

      {assessments.data?.length ? (
        <Card>
          <CardHeader
            title="Assessment history"
            subtitle="Measured proficiency, weak areas and what changed as a result"
          />
          <ul className="divide-y divide-slate-100">
            {assessments.data
              .filter((item) => item.status === "completed")
              .map((item) => (
                <li key={item.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium text-slate-900">
                      {item.skill_name}
                    </span>
                    <span className="mt-0.5 block text-xs text-slate-500">
                      {item.weak_topics.length
                        ? `Weak: ${item.weak_topics.join(", ")}`
                        : "No weak areas flagged"}
                    </span>
                  </span>
                  <span className="tabular text-sm text-slate-600">
                    Score {Math.round(item.score ?? 0)}%
                  </span>
                  <Badge
                    tone={
                      (item.estimated_proficiency ?? 0) >= 70
                        ? "emerald"
                        : (item.estimated_proficiency ?? 0) >= 40
                          ? "amber"
                          : "rose"
                    }
                  >
                    {Math.round(item.estimated_proficiency ?? 0)}% proficiency
                  </Badge>
                </li>
              ))}
          </ul>
        </Card>
      ) : null}

      {detail ? (
        <Modal open onClose={() => setDetail(null)} title={detail.name} width="max-w-3xl">
          <div className="space-y-5">
            <p className="text-sm leading-relaxed text-slate-600">{detail.description}</p>

            <div className="grid gap-3 sm:grid-cols-3">
              <MiniStat label="Current" value={`${Math.round(detail.current)}%`} />
              <MiniStat label="Target" value={`${Math.round(detail.target)}%`} />
              <MiniStat
                label="Priority"
                value={detail.priority.toFixed(0)}
                hint={`importance ${detail.importance.toFixed(2)}`}
              />
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
              <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <IconTarget className="h-3.5 w-3.5" />
                Position in your graph
              </p>
              <ul className="mt-2 space-y-1 text-sm text-slate-700">
                <li>
                  {detail.blockers.length ? (
                    <span className="flex items-center gap-1.5 text-amber-800">
                      <IconAlert className="h-3.5 w-3.5" />
                      Blocked by{" "}
                      {detail.blockers.map((blocker) => blocker.name).join(", ")}
                    </span>
                  ) : (
                    <span className="flex items-center gap-1.5 text-emerald-800">
                      <IconCheck className="h-3.5 w-3.5" />
                      Prerequisites satisfied - you can start this now
                    </span>
                  )}
                </li>
                {detail.unlock_count ? (
                  <li>
                    Unlocks {detail.unlock_count} later skill
                    {detail.unlock_count === 1 ? "" : "s"}: {detail.unlocks.slice(0, 4).join(", ")}
                  </li>
                ) : null}
                <li className="text-slate-500">
                  Estimated {detail.estimated_hours}h of study · difficulty {detail.difficulty}/5 ·
                  origin: {detail.origin === "prerequisite" ? "prerequisite of your goal" : "required by your goal"}
                </li>
              </ul>
            </div>

            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Best resources to close this gap
              </p>
              {detailResources === null ? (
                <LoadingCard lines={2} title={false} />
              ) : detailResources.length ? (
                <div className="space-y-2.5">
                  {detailResources.slice(0, 3).map((resource) => (
                    <ResourceCard
                      key={resource.resource_id}
                      resource={resource}
                      learnerId={id}
                      dense
                    />
                  ))}
                </div>
              ) : (
                <EmptyState title="No resources indexed for this skill yet" />
              )}
            </div>

            <div className="flex flex-wrap gap-2 border-t border-slate-200 pt-4">
              <Button
                variant="primary"
                onClick={() => {
                  setAssessment({ skillId: detail.skill_id, skillName: detail.name });
                  setDetail(null);
                }}
              >
                Take an assessment
              </Button>
              <Button
                loading={busySkill === detail.skill_id}
                onClick={() => markKnown(detail.skill_id, detail.name)}
              >
                I already know this
              </Button>
            </div>
          </div>
        </Modal>
      ) : null}

      {assessment ? (
        <AssessmentRunner
          open
          learnerId={id}
          skillId={assessment.skillId}
          skillName={assessment.skillName}
          onClose={() => setAssessment(null)}
          onCompleted={() => {
            gaps.reload();
            profile.reload();
            assessments.reload();
          }}
        />
      ) : null}
    </div>
  );
}

function MiniStat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 px-3.5 py-2.5">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="tabular mt-0.5 text-lg font-semibold text-slate-900">{value}</p>
      {hint ? <p className="text-xs text-slate-400">{hint}</p> : null}
    </div>
  );
}
