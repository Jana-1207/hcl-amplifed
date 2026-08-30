/**
 * Learning assistant.
 *
 * The assistant has the learner's real profile, gaps and roadmap in context,
 * and can request one plan change per message. Changes it makes are applied
 * through the same adaptation pipeline as the UI buttons and are shown inline.
 */

import { useEffect, useRef, useState } from "react";
import { api, useApi } from "../api/client";
import type { AssistantAction, ChatMessage } from "../api/types";
import { AssessmentRunner } from "../components/AssessmentRunner";
import { IconCheck, IconRefresh, IconSend } from "../components/icons";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  PageHeader,
  Spinner,
  SourceTag,
} from "../components/ui";
import { aiLive } from "../components/AppShell";
import { useAppState } from "../state/AppState";

const PROMPTS = [
  "Why am I learning this?",
  "What should I do next?",
  "I already know CNNs.",
  "I only have 4 hours this week.",
  "Can I skip Transformers?",
  "How am I doing?",
];

export function Assistant() {
  const { learnerId, notifyAdaptation, meta } = useAppState();
  const id = learnerId!;
  const history = useApi(() => api.chatHistory(id), [id]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [assessment, setAssessment] = useState<{ skillId: string; skillName: string } | null>(null);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (history.data) setMessages(history.data);
  }, [history.data]);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || sending) return;
    setInput("");
    setSending(true);
    setError(null);
    const optimistic: ChatMessage = {
      role: "user",
      content: message,
      actions: [],
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, optimistic]);
    try {
      const response = await api.chat(id, message);
      setSource(response.ai_source);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: response.reply,
          actions: response.action ? [response.action] : [],
          created_at: new Date().toISOString(),
        },
      ]);
      if (response.action?.kind === "start_assessment" && response.action.skill_id) {
        setAssessment({
          skillId: response.action.skill_id,
          skillName: response.action.skill_name ?? "this skill",
        });
      }
      if (response.adapted && response.revision) {
        notifyAdaptation(response.revision.headline, response.revision);
      } else if (response.action?.headline) {
        notifyAdaptation(response.action.headline);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "The assistant is unavailable");
    } finally {
      setSending(false);
    }
  }

  async function clear() {
    try {
      await api.clearChat(id);
      setMessages([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not clear the conversation");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Learning assistant"
        title="Ask about your plan - and change it"
        description="The assistant reads your live profile, gaps and roadmap. Tell it what you already know or how much time you have and it will adapt the plan, not just reply."
        action={
          messages.length ? (
            <Button size="sm" onClick={clear}>
              <IconRefresh className="h-3.5 w-3.5" />
              Clear
            </Button>
          ) : undefined
        }
      />

      <div className="grid gap-6 lg:grid-cols-4">
        <Card className="flex min-h-[32rem] min-w-0 flex-col lg:col-span-3">
          <div ref={scroller} className="flex-1 space-y-4 overflow-y-auto px-5 py-5">
            {history.loading ? (
              <div className="flex items-center gap-2 text-sm text-slate-500">
                <Spinner className="h-3.5 w-3.5" /> Loading conversation...
              </div>
            ) : null}

            {!messages.length && !history.loading ? (
              <div className="py-8 text-center">
                <h2 className="text-sm font-semibold text-slate-900">
                  Nothing asked yet
                </h2>
                <p className="mx-auto mt-1 max-w-sm text-sm text-slate-500">
                  Try one of the prompts on the right, or ask anything about why a skill is on your
                  roadmap.
                </p>
              </div>
            ) : null}

            {messages.map((message, index) => (
              <div
                key={index}
                className={message.role === "user" ? "flex justify-end" : "flex justify-start"}
              >
                <div className="max-w-[85%]">
                  <div
                    className={`rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                      message.role === "user"
                        ? "rounded-br-sm bg-slate-900 text-white"
                        : "rounded-bl-sm bg-slate-100 text-slate-800"
                    }`}
                  >
                    {message.content}
                  </div>
                  {message.actions?.map((action, actionIndex) => (
                    <ActionChip key={actionIndex} action={action} />
                  ))}
                </div>
              </div>
            ))}

            {sending ? (
              <div className="flex items-center gap-2 text-sm text-slate-500">
                <Spinner className="h-3.5 w-3.5" /> Checking your roadmap...
              </div>
            ) : null}
          </div>

          {error ? (
            <div className="px-5 pb-3">
              <ErrorState message={error} />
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
              rows={1}
              placeholder="Ask about your roadmap..."
              className="min-h-[2.5rem] flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600"
              aria-label="Message the assistant"
            />
            <Button type="submit" variant="primary" disabled={!input.trim() || sending}>
              <IconSend className="h-3.5 w-3.5" />
              Send
            </Button>
          </form>
        </Card>

        <div className="min-w-0 space-y-4">
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-900">Try asking</h2>
            <div className="mt-3 space-y-1.5">
              {PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => send(prompt)}
                  disabled={sending}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-xs text-slate-600 transition-colors hover:border-brand-300 hover:bg-brand-50 hover:text-slate-900 disabled:opacity-50"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-900">What it can change</h2>
            <ul className="mt-2.5 space-y-1.5 text-xs leading-relaxed text-slate-600">
              <li className="flex gap-2">
                <IconCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-700" />
                Mark a skill as already known and drop it from the plan
              </li>
              <li className="flex gap-2">
                <IconCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-700" />
                Raise or lower difficulty for a topic
              </li>
              <li className="flex gap-2">
                <IconCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-700" />
                Reschedule around your weekly hours
              </li>
              <li className="flex gap-2">
                <IconCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-700" />
                Start an assessment when it needs evidence
              </li>
            </ul>
            <div className="mt-3 border-t border-slate-200 pt-3">
              <SourceTag source={source ?? (aiLive(meta) ? "llm" : "deterministic")} />
              <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">
                {aiLive(meta)
                  ? "Replies are drafted by the model from your structured context. Plan changes are validated and executed server-side."
                  : "Replies are composed from your data by the rule-based engine. Plan changes still work."}
              </p>
            </div>
          </Card>
        </div>
      </div>

      {assessment ? (
        <AssessmentRunner
          open
          learnerId={id}
          skillId={assessment.skillId}
          skillName={assessment.skillName}
          onClose={() => setAssessment(null)}
        />
      ) : null}
    </div>
  );
}

function ActionChip({ action }: { action: AssistantAction }) {
  const labels: Record<string, string> = {
    mark_known: "Plan updated",
    too_easy: "Difficulty raised",
    too_hard: "Revision added",
    change_availability: "Rescheduled",
    start_assessment: "Assessment started",
  };
  return (
    <div className="mt-1.5 flex items-start gap-2 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2">
      <Badge tone="brand">{labels[action.kind] ?? action.kind}</Badge>
      <span className="text-xs leading-relaxed text-brand-900">{action.headline}</span>
    </div>
  );
}
