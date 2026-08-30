/**
 * Job-description mode.
 *
 * Paste a posting, get its requirements mapped onto the skill graph, compared
 * against the learner model, and turned into a job-specific roadmap that can be
 * adopted as the active goal.
 */

import { useState } from "react";
import { api, useApi } from "../api/client";
import type { JobAnalysis, JobMatchedSkill } from "../api/types";
import { IconAlert, IconBriefcase, IconCheck, IconTarget } from "../components/icons";
import { SkillMeter } from "../components/SkillMeter";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  PageHeader,
  ProgressRing,
  SourceTag,
  StatTile,
} from "../components/ui";
import { useAppState } from "../state/AppState";

const SAMPLE = `Senior AI Engineer - Northwind Labs (Remote)

We are building retrieval-grounded assistants for regulated industries.

Requirements:
- Strong Python and production engineering habits
- Deep learning with PyTorch, including transformer architectures
- Experience shipping RAG pipelines: chunking, embeddings, vector search, reranking
- Building agentic workflows with tool calling
- FastAPI services deployed with Docker on AWS
- Evaluation discipline: you can prove a model change made things better

Nice to have:
- Fine-tuning with LoRA/PEFT
- MLOps and model monitoring
- Kubernetes, Terraform`;

export function JobMatch() {
  const { learnerId, revision, notifyAdaptation } = useAppState();
  const id = learnerId!;
  const jobs = useApi(() => api.jobs(id), [id, revision]);
  const [text, setText] = useState("");
  const [analysis, setAnalysis] = useState<JobAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [adopting, setAdopting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function analyze() {
    if (text.trim().length < 40) {
      setError("Paste a bit more of the posting - at least a few requirement lines.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await api.analyzeJob(id, text);
      setAnalysis(result);
      jobs.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not analyse that posting");
    } finally {
      setLoading(false);
    }
  }

  async function loadSaved(jobId: string) {
    setLoading(true);
    setError(null);
    try {
      setAnalysis(await api.job(id, jobId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load that analysis");
    } finally {
      setLoading(false);
    }
  }

  async function toggleGoal() {
    if (!analysis) return;
    setAdopting(true);
    setError(null);
    try {
      const result = analysis.is_active_goal
        ? await api.releaseJob(id, analysis.job_id)
        : await api.adoptJob(id, analysis.job_id);
      notifyAdaptation(result.headline, result.revision);
      setAnalysis({ ...analysis, is_active_goal: !analysis.is_active_goal });
      jobs.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change your goal");
    } finally {
      setAdopting(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Career targeting"
        title="Turn a job description into a learning plan"
        description="The posting is read into the same skill graph your profile uses, so the comparison is like-for-like: what the role needs, what you have, and the shortest prerequisite-valid path between them."
      />

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="min-w-0 lg:col-span-2">
          <CardHeader title="Paste a job description" subtitle="Requirements section is enough" />
          <div className="p-5">
            <textarea
              value={text}
              onChange={(event) => setText(event.target.value)}
              rows={14}
              placeholder="Paste the posting here..."
              className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2.5 font-mono text-xs leading-relaxed text-slate-800 placeholder:text-slate-400 focus:border-brand-600"
              aria-label="Job description"
            />
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="primary" onClick={analyze} loading={loading}>
                <IconBriefcase className="h-3.5 w-3.5" />
                Analyse posting
              </Button>
              <Button onClick={() => setText(SAMPLE)}>Use sample</Button>
              {text ? <Button variant="ghost" onClick={() => setText("")}>Clear</Button> : null}
            </div>
            {error ? <p className="mt-3 text-sm text-rose-600">{error}</p> : null}
          </div>

          {jobs.data?.length ? (
            <div className="border-t border-slate-200 p-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Previously analysed
              </p>
              <ul className="mt-2 space-y-1.5">
                {jobs.data.map((job) => (
                  <li key={job.id}>
                    <button
                      onClick={() => loadSaved(job.id)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-left text-xs transition-colors hover:border-brand-300 hover:bg-brand-50"
                    >
                      <span className="min-w-0">
                        <span className="block truncate font-medium text-slate-800">
                          {job.title}
                        </span>
                        <span className="text-slate-500">{job.skill_count} skills matched</span>
                      </span>
                      {job.is_active_goal ? <Badge tone="brand">Active goal</Badge> : null}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </Card>

        <div className="min-w-0 lg:col-span-3">
          {analysis ? (
            <AnalysisView
              analysis={analysis}
              onToggleGoal={toggleGoal}
              adopting={adopting}
            />
          ) : (
            <Card className="p-8">
              <EmptyState
                icon={<IconBriefcase className="h-5 w-5" />}
                title="No posting analysed yet"
                description="Paste a real job description, or load the sample, and you will get a requirement-by-requirement gap analysis plus a roadmap targeted at that specific role."
              />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

function AnalysisView({
  analysis,
  onToggleGoal,
  adopting,
}: {
  analysis: JobAnalysis;
  onToggleGoal: () => void;
  adopting: boolean;
}) {
  const [tab, setTab] = useState<"gaps" | "roadmap">("gaps");

  return (
    <div className="space-y-4">
      <Card className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold text-slate-900">{analysis.title}</h2>
              {analysis.seniority && analysis.seniority !== "unspecified" ? (
                <Badge tone="neutral">{analysis.seniority}</Badge>
              ) : null}
              {analysis.is_active_goal ? <Badge tone="brand">Active goal</Badge> : null}
              <SourceTag source={analysis.ai_source} />
            </div>
            <p className="mt-1.5 text-sm text-slate-600">
              {analysis.matched.length} requirements mapped onto the skill graph ·{" "}
              {analysis.satisfied.length} already met · {analysis.missing.length} not started
            </p>
            <div className="mt-4">
              <Button variant="primary" onClick={onToggleGoal} loading={adopting}>
                {analysis.is_active_goal ? "Return to my career goal" : "Use this as my goal"}
              </Button>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <ProgressRing value={analysis.readiness} sublabel="ready" />
            <div className="text-sm">
              <p className="font-medium text-slate-900">Role readiness</p>
              <p className="mt-0.5 text-slate-500">
                {analysis.estimated_weeks} weeks of study to close the gaps
              </p>
            </div>
          </div>
        </div>
      </Card>

      <div className="flex gap-1 rounded-lg border border-slate-200 bg-white p-1">
        {(["gaps", "roadmap"] as const).map((key) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
              tab === key ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            {key === "gaps" ? "Requirement gaps" : `Roadmap (${analysis.roadmap_preview.length} phases)`}
          </button>
        ))}
      </div>

      {tab === "gaps" ? (
        <div className="space-y-4">
          <RequirementGroup
            title="Missing"
            tone="rose"
            description="No evidence in your profile yet"
            items={analysis.missing}
          />
          <RequirementGroup
            title="Partially covered"
            tone="amber"
            description="Some ability, below what the posting expects"
            items={analysis.partial}
          />
          <RequirementGroup
            title="Already satisfied"
            tone="emerald"
            description="You meet or exceed the bar"
            items={analysis.satisfied}
          />

          {analysis.unmatched_terms.length ? (
            <Card className="p-4">
              <p className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <IconAlert className="h-4 w-4 text-slate-400" />
                Mentioned but not in our catalog
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {analysis.unmatched_terms.map((term) => (
                  <Badge key={term} tone="neutral">
                    {term}
                  </Badge>
                ))}
              </div>
              <p className="mt-2 text-xs text-slate-500">
                These are reported rather than silently dropped - the roadmap only covers skills the
                catalog can actually teach and assess.
              </p>
            </Card>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {analysis.roadmap_preview.length ? (
            analysis.roadmap_preview.map((phase) => (
              <Card key={phase.id} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2.5">
                    <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-100 text-xs font-semibold text-slate-600">
                      {phase.order}
                    </span>
                    <span className="text-sm font-semibold text-slate-900">{phase.title}</span>
                  </span>
                  <span className="text-xs text-slate-500">
                    Weeks {phase.start_week}-{phase.end_week} · {phase.estimated_hours}h
                  </span>
                </div>
                <div className="mt-3 divide-y divide-slate-100">
                  {phase.skills.map((skill) => (
                    <SkillMeter
                      key={skill.skill_id}
                      name={skill.name}
                      current={skill.current}
                      target={skill.target}
                      status={skill.status}
                      compact
                    />
                  ))}
                </div>
                {phase.resources.length ? (
                  <ul className="mt-3 space-y-1">
                    {phase.resources.slice(0, 3).map((resource) => (
                      <li key={resource.resource_id} className="flex gap-2 text-xs text-slate-600">
                        <IconTarget className="mt-0.5 h-3 w-3 shrink-0 text-slate-400" />
                        {resource.title}
                        <span className="text-slate-400">· {resource.provider}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </Card>
            ))
          ) : (
            <EmptyState
              title="Nothing to schedule"
              description="Your profile already covers every requirement in this posting."
            />
          )}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile label="Requirements" value={analysis.matched.length} hint="Mapped to skills" />
        <StatTile
          label="Ready"
          value={`${analysis.readiness}%`}
          tone="brand"
          hint="Weighted by importance"
        />
        <StatTile label="Time to close" value={`${analysis.estimated_weeks}w`} hint="At your pace" />
      </div>
    </div>
  );
}

function RequirementGroup({
  title,
  description,
  items,
  tone,
}: {
  title: string;
  description: string;
  items: JobMatchedSkill[];
  tone: "rose" | "amber" | "emerald";
}) {
  if (!items.length) return null;
  const border =
    tone === "rose" ? "border-rose-200" : tone === "amber" ? "border-amber-200" : "border-emerald-200";
  return (
    <Card className={border}>
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            {tone === "emerald" ? <IconCheck className="h-4 w-4 text-emerald-600" /> : null}
            {title}
            <Badge tone={tone}>{items.length}</Badge>
          </span>
        }
        subtitle={description}
      />
      <div className="divide-y divide-slate-100 px-5">
        {items.map((item) => (
          <div key={item.skill_id} className="py-1">
            <SkillMeter
              name={item.name}
              current={item.current}
              target={item.target}
              status={item.status}
              compact
              right={
                <span className="hidden text-xs text-slate-400 sm:inline">
                  weight {item.importance.toFixed(2)}
                </span>
              }
            />
            {item.evidence ? (
              <p className="pb-2.5 text-xs italic text-slate-500">"{item.evidence}"</p>
            ) : null}
          </div>
        ))}
      </div>
    </Card>
  );
}
