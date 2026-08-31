/**
 * Landing + conversational onboarding.
 *
 * The learner types in plain language; each turn we re-extract a structured
 * profile from the whole transcript and show it live next to the conversation,
 * so it is obvious the system is understanding rather than just chatting.
 */

import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { DraftProfile } from "../api/types";
import { Logo, aiLive } from "../components/AppShell";
import { IconArrowRight, IconCheck, IconSend, IconTarget } from "../components/icons";
import { Badge, Button, Card, ErrorState, Spinner, StatusBadge } from "../components/ui";
import { useAppState } from "../state/AppState";

const GREETING =
  "Tell me what you want to learn and where you are today. Plain language is fine - for example your goal, what you can already do, and how much time you have each week.";

const EXAMPLES = [
  "I want to become an AI engineer. I know Python and basic machine learning but I haven't worked with deep learning or deployment. I can spend 8 hours per week.",
  "I'm a data analyst moving into machine learning engineering. Strong SQL and pandas, no deep learning. 5 hours a week, 6 month target.",
  "Complete beginner aiming for a data scientist role. I can study 10 hours a week and prefer videos.",
];

type Turn = { role: "user" | "assistant"; content: string };

export function Onboarding() {
  const navigate = useNavigate();
  const { setLearnerId, meta, user, signOut } = useAppState();
  const [turns, setTurns] = useState<Turn[]>([{ role: "assistant", content: GREETING }]);
  const [input, setInput] = useState("");
  const [draft, setDraft] = useState<DraftProfile | null>(null);
  const [ready, setReady] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [building, setBuilding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [turns, thinking]);

  const userTurns = turns.filter((turn) => turn.role === "user");

  async function send(text: string) {
    const message = text.trim();
    if (!message || thinking) return;
    const next: Turn[] = [...turns, { role: "user", content: message }];
    setTurns(next);
    setInput("");
    setThinking(true);
    setError(null);
    try {
      const response = await api.onboardingMessage(
        next.filter((turn) => turn.role === "user").map((turn) => ({ role: "user", content: turn.content })),
      );
      setTurns([...next, { role: "assistant", content: response.reply }]);
      setDraft(response.draft);
      setReady(response.ready);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the service");
      setTurns(next);
    } finally {
      setThinking(false);
    }
  }

  async function build() {
    if (!userTurns.length) return;
    setBuilding(true);
    setError(null);
    try {
      const result = await api.onboardingComplete({
        messages: userTurns.map((turn) => ({ role: "user", content: turn.content })),
      });
      setLearnerId(result.learner.id);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not build your roadmap");
      setBuilding(false);
    }
  }

  async function loadDemo() {
    setBuilding(true);
    setError(null);
    try {
      const result = await api.onboardingDemo();
      setLearnerId(result.learner.id);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the demo profile");
      setBuilding(false);
    }
  }

  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-slate-200">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-3">
            {meta ? (
              <Badge tone={aiLive(meta) ? "brand" : "neutral"}>
                {aiLive(meta) ? `AI-assisted · ${meta.ai.provider_label}` : "Deterministic mode"}
              </Badge>
            ) : null}
            <Button size="sm" onClick={loadDemo} loading={building}>
              Load demo profile
            </Button>
            {user ? (
              <div className="flex items-center gap-2 border-l border-slate-200 pl-3">
                <span className="hidden max-w-[8rem] truncate text-xs text-slate-500 sm:inline">
                  {user.display_name}
                </span>
                <Button size="sm" variant="ghost" onClick={signOut}>
                  Sign out
                </Button>
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-14">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-brand-700">
            Personalised learning paths
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
            Stop collecting courses. Get the right sequence.
          </h1>
          <p className="mt-3 text-base leading-relaxed text-slate-600">
            LearnPath maps what you can do today against what your goal actually requires, then
            builds a prerequisite-aware roadmap and keeps adapting it as you learn. Every
            recommendation comes with the reasoning behind it.
          </p>
        </div>

        <div className="mt-8 grid gap-6 lg:grid-cols-5">
          {/* Conversation */}
          <Card className="flex min-h-[30rem] min-w-0 flex-col lg:col-span-3">
            <div className="border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-semibold text-slate-900">Tell us about your goal</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                No forms. We extract the structure from what you write.
              </p>
            </div>

            <div ref={scroller} className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
              {turns.map((turn, index) => (
                <div
                  key={index}
                  className={turn.role === "user" ? "flex justify-end" : "flex justify-start"}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                      turn.role === "user"
                        ? "rounded-br-sm bg-slate-900 text-white"
                        : "rounded-bl-sm bg-slate-100 text-slate-800"
                    }`}
                  >
                    {turn.content}
                  </div>
                </div>
              ))}
              {thinking ? (
                <div className="flex items-center gap-2 text-sm text-slate-500">
                  <Spinner className="h-3.5 w-3.5" /> Reading your background...
                </div>
              ) : null}
            </div>

            {userTurns.length === 0 ? (
              <div className="border-t border-slate-200 px-5 py-3">
                <p className="mb-2 text-xs font-medium text-slate-500">Try one of these</p>
                <div className="space-y-1.5">
                  {EXAMPLES.map((example) => (
                    <button
                      key={example}
                      onClick={() => send(example)}
                      className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-xs leading-relaxed text-slate-600 transition-colors hover:border-brand-300 hover:bg-brand-50 hover:text-slate-900"
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            <form
              className="flex items-end gap-2 border-t border-slate-200 px-5 py-3.5"
              onSubmit={(event) => {
                event.preventDefault();
                void send(input);
              }}
            >
              <textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void send(input);
                  }
                }}
                rows={2}
                placeholder="I want to become an AI engineer..."
                className="min-h-[3rem] flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600"
                aria-label="Describe your goal"
              />
              <Button type="submit" variant="primary" disabled={!input.trim() || thinking}>
                <IconSend className="h-3.5 w-3.5" />
                Send
              </Button>
            </form>
          </Card>

          {/* Live extraction */}
          <div className="min-w-0 space-y-4 lg:col-span-2">
            <Card className="p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">What we understood</h2>
                {draft ? (
                  <Badge tone={ready ? "emerald" : "amber"}>
                    {ready ? "Ready" : "Needs detail"}
                  </Badge>
                ) : null}
              </div>

              {!draft ? (
                <p className="mt-3 text-sm leading-relaxed text-slate-500">
                  Your structured profile appears here as you type - goal, skills with estimated
                  proficiency, available time and learning preferences.
                </p>
              ) : (
                <dl className="mt-4 space-y-3.5">
                  <Field label="Goal">
                    {draft.target_role_title ? (
                      <span className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-900">
                        <IconTarget className="h-3.5 w-3.5 text-brand-700" />
                        {draft.target_role_title}
                      </span>
                    ) : (
                      <span className="text-sm text-slate-400">Not identified yet</span>
                    )}
                  </Field>
                  <Field label="Experience level">
                    <span className="text-sm capitalize text-slate-800">
                      {draft.experience_level}
                    </span>
                  </Field>
                  <Field label="Time available">
                    <span className="text-sm text-slate-800">
                      {draft.weekly_hours > 0 ? `${draft.weekly_hours} hrs/week` : "Not stated"}
                      {draft.target_weeks > 0 ? ` · ${draft.target_weeks} week target` : ""}
                    </span>
                  </Field>
                  {draft.preferred_formats.length ? (
                    <Field label="Prefers">
                      <div className="flex flex-wrap gap-1">
                        {draft.preferred_formats.map((format) => (
                          <Badge key={format}>{format}</Badge>
                        ))}
                      </div>
                    </Field>
                  ) : null}
                  <Field label={`Skills detected (${draft.skills.length})`}>
                    {draft.skills.length ? (
                      <ul className="mt-1 space-y-1.5">
                        {draft.skills.slice(0, 8).map((skill) => (
                          <li key={skill.skill_id} className="flex items-center justify-between gap-2">
                            <span className="truncate text-sm text-slate-700">{skill.name}</span>
                            <span className="flex shrink-0 items-center gap-2">
                              <span className="tabular text-xs text-slate-500">
                                {Math.round(skill.proficiency)}%
                              </span>
                              <StatusBadge status={skill.stated ? "on_track" : "missing"} />
                            </span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-sm text-slate-400">None yet</span>
                    )}
                  </Field>
                </dl>
              )}
            </Card>

            {error ? <ErrorState message={error} /> : null}

            <Button
              variant="primary"
              className="w-full"
              onClick={build}
              disabled={!userTurns.length}
              loading={building}
            >
              Build my roadmap
              <IconArrowRight className="h-3.5 w-3.5" />
            </Button>
            {draft && !ready ? (
              <p className="text-center text-xs text-slate-500">
                You can build now - we will use sensible defaults for anything missing.
              </p>
            ) : null}
          </div>
        </div>

        {/* How it works */}
        <section className="mt-14 border-t border-slate-200 pt-10">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
            How the roadmap is built
          </h2>
          <ol className="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                title: "Understand you",
                body: "Your message is parsed into a structured profile: goal, skills, proficiency, time and preferences.",
              },
              {
                title: "Measure the gap",
                body: "Your skills are compared against what the role actually requires, weighted by importance and prerequisite depth.",
              },
              {
                title: "Sequence the work",
                body: "A prerequisite graph orders what you need. Anything you already know is dropped, not repeated.",
              },
              {
                title: "Adapt as you go",
                body: "Assessments, completions and feedback update your profile, and the roadmap changes with reasons attached.",
              },
            ].map((step, index) => (
              <li key={step.title}>
                <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-900 text-xs font-semibold text-white">
                  {index + 1}
                </span>
                <h3 className="mt-3 text-sm font-semibold text-slate-900">{step.title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-slate-600">{step.body}</p>
              </li>
            ))}
          </ol>

          {meta ? (
            <p className="mt-8 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
              <IconCheck className="h-3.5 w-3.5 text-brand-700" />
              Catalog: {meta.catalog.skills} skills, {meta.catalog.resources} curated resources,{" "}
              {meta.catalog.questions} assessment items across {meta.catalog.roles} target roles.
            </p>
          ) : null}
        </section>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-1">{children}</dd>
    </div>
  );
}
