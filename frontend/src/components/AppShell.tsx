/**
 * Application chrome: sidebar navigation on desktop, a compact tab strip on
 * small screens, and a header that always shows the active goal.
 */

import { NavLink, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { useAppState } from "../state/AppState";
import {
  IconBriefcase,
  IconChart,
  IconChat,
  IconRoute,
  IconTarget,
  IconUser,
} from "./icons";
import { Badge } from "./ui";
import type { Meta } from "../api/types";

/** AI is only "live" when it is configured, verified, and not circuit-broken. */
export function aiLive(meta: Meta | null): boolean {
  return Boolean(meta?.ai.enabled && meta.ai.verified !== false && !meta.ai.paused);
}

const NAV = [
  { to: "/", label: "Dashboard", icon: IconChart, end: true },
  { to: "/roadmap", label: "Roadmap", icon: IconRoute, end: false },
  { to: "/skills", label: "Skills & gaps", icon: IconTarget, end: false },
  { to: "/assistant", label: "Assistant", icon: IconChat, end: false },
  { to: "/jobs", label: "Job match", icon: IconBriefcase, end: false },
];

export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-900 text-white">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M4 18V9M10 18V5M16 18v-6M20 18v-3" />
        </svg>
      </span>
      <span className="text-sm font-semibold tracking-tight text-slate-900">LearnPath</span>
    </span>
  );
}

export function AppShell({
  children,
  learnerName,
  goalTitle,
}: {
  children: ReactNode;
  learnerName?: string;
  goalTitle?: string;
}) {
  const { meta, user, setLearnerId, signOut } = useAppState();
  const location = useLocation();
  const active = NAV.find((item) =>
    item.end ? location.pathname === item.to : location.pathname.startsWith(item.to),
  );

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Sidebar - desktop */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-14 items-center border-b border-slate-200 px-5">
          <Logo />
        </div>
        <nav className="flex-1 space-y-0.5 p-3">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-slate-100 text-slate-900"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`
              }
            >
              <item.icon className="h-4 w-4" />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-200 p-3">
          <div className="rounded-lg bg-slate-50 px-3 py-2.5">
            <p className="text-xs font-medium text-slate-500">Intelligence mode</p>
            <div className="mt-1.5">
              {meta ? (
                <Badge tone={aiLive(meta) ? "brand" : meta.ai.enabled ? "amber" : "neutral"}>
                  {aiLive(meta)
                    ? `${meta.ai.provider_label} · ${meta.ai.model}`
                    : meta.ai.paused
                      ? "AI paused - using rules"
                      : meta.ai.enabled
                        ? "AI unreachable"
                        : "Deterministic"}
                </Badge>
              ) : (
                <Badge tone="neutral">Checking...</Badge>
              )}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
              {aiLive(meta)
                ? "Language understanding and explanations are AI-assisted. Ranking and sequencing stay deterministic."
                : meta?.ai.paused
                  ? "The provider is rate-limited or unreachable, so calls are paused and the rule-based engines are handling everything."
                  : meta?.ai.enabled
                    ? "A provider is configured but the last check failed, so the rule-based engines are handling everything."
                    : "Running without an API key. Every feature works using the rule-based engines."}
            </p>
          </div>
          <button
            onClick={() => setLearnerId(null)}
            className="mt-2 w-full rounded-lg px-3 py-2 text-left text-xs font-medium text-slate-500 transition-colors hover:bg-slate-50 hover:text-slate-800"
          >
            Start a new profile
          </button>
          {user ? (
            <div className="mt-2 border-t border-slate-200 pt-2">
              <p className="truncate px-3 text-xs text-slate-500">
                Signed in as <span className="font-medium text-slate-700">{user.display_name}</span>
              </p>
              <button
                onClick={signOut}
                className="mt-1 w-full rounded-lg px-3 py-2 text-left text-xs font-medium text-slate-500 transition-colors hover:bg-slate-50 hover:text-slate-800"
              >
                Sign out
              </button>
            </div>
          ) : null}
        </div>
      </aside>

      <div className="lg:pl-60">
        {/* Header */}
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
          <div className="flex h-14 items-center justify-between gap-4 px-4 sm:px-6">
            <div className="flex min-w-0 items-center gap-3">
              <span className="lg:hidden">
                <Logo />
              </span>
              <div className="hidden min-w-0 lg:block">
                <h1 className="truncate text-sm font-semibold text-slate-900">
                  {active?.label ?? "LearnPath"}
                </h1>
                {goalTitle ? (
                  <p className="truncate text-xs text-slate-500">Goal: {goalTitle}</p>
                ) : null}
              </div>
            </div>
            <div className="flex items-center gap-3">
              {learnerName ? (
                <div className="flex items-center gap-2 rounded-full border border-slate-200 py-1 pl-1 pr-3">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-100 text-slate-500">
                    <IconUser className="h-3.5 w-3.5" />
                  </span>
                  <span className="max-w-[10rem] truncate text-xs font-medium text-slate-700">
                    {learnerName}
                  </span>
                </div>
              ) : null}
              <button
                onClick={signOut}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 lg:hidden"
              >
                Sign out
              </button>
            </div>
          </div>

          {/* Tabs - mobile */}
          <nav className="flex gap-1 overflow-x-auto border-t border-slate-200 px-3 py-2 lg:hidden">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                    isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
                  }`
                }
              >
                <item.icon className="h-3.5 w-3.5" />
                {item.label}
              </NavLink>
            ))}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-8">{children}</main>
      </div>
    </div>
  );
}
