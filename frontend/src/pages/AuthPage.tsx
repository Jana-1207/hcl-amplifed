/**
 * Sign up / log in.
 *
 * This is the first screen. It keeps the landing page's visual language - same
 * header, same pitch - so signing up feels like part of the product rather
 * than a gate in front of it. Sign-up is the default; the log-in button
 * switches modes without leaving the page.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Logo } from "../components/AppShell";
import { IconArrowRight, IconCheck, IconUser } from "../components/icons";
import { Badge, Button, Card } from "../components/ui";
import { useAppState } from "../state/AppState";

type Mode = "signup" | "login";

const POINTS = [
  "A prerequisite-ordered roadmap, not a pile of course links",
  "Every recommendation shows the reasoning behind it",
  "Assessments and feedback reshape the plan as you go",
];

export function AuthPage() {
  const navigate = useNavigate();
  const { signIn, meta } = useAppState();
  const [mode, setMode] = useState<Mode>("signup");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSignup = mode === "signup";

  function switchMode(next: Mode) {
    setMode(next);
    setError(null);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed || !password) {
      setError("Enter a name and a password.");
      return;
    }
    if (isSignup && password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const result = isSignup
        ? await api.signup(trimmed, password)
        : await api.login(trimmed, password);
      signIn(result);
      // A returning account with a profile goes straight to the dashboard.
      navigate(result.learner_id ? "/" : "/start", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-slate-200">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-3">
            {meta ? (
              <span className="hidden text-xs text-slate-500 sm:inline">
                {meta.catalog.skills} skills · {meta.catalog.resources} resources
              </span>
            ) : null}
            <Button size="sm" onClick={() => switchMode(isSignup ? "login" : "signup")}>
              {isSignup ? "Log in" : "Create account"}
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-2 lg:gap-16 lg:py-20">
        {/* Pitch - same voice as the landing page */}
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-brand-700">
            Personalised learning paths
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
            Stop collecting courses. Get the right sequence.
          </h1>
          <p className="mt-3 max-w-lg text-base leading-relaxed text-slate-600">
            LearnPath maps what you can do today against what your goal actually requires, then
            builds a roadmap that respects prerequisites and keeps adapting as you learn.
          </p>
          <ul className="mt-6 space-y-2.5">
            {POINTS.map((point) => (
              <li key={point} className="flex gap-2.5 text-sm text-slate-700">
                <IconCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand-700" />
                {point}
              </li>
            ))}
          </ul>
        </div>

        {/* Credentials */}
        <div className="min-w-0">
          <Card className="p-6 sm:p-7">
            <div className="flex items-center gap-3">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                <IconUser className="h-4 w-4" />
              </span>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  {isSignup ? "Create your account" : "Welcome back"}
                </h2>
                <p className="text-sm text-slate-500">
                  {isSignup
                    ? "Your roadmap and progress are saved to this account."
                    : "Sign in to pick up where you left off."}
                </p>
              </div>
            </div>

            <form className="mt-6 space-y-4" onSubmit={submit}>
              <div>
                <label
                  htmlFor="auth-name"
                  className="block text-xs font-medium uppercase tracking-wide text-slate-500"
                >
                  Name
                </label>
                <input
                  id="auth-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  autoComplete="username"
                  autoFocus
                  placeholder="e.g. priya"
                  className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600"
                />
              </div>

              <div>
                <label
                  htmlFor="auth-password"
                  className="block text-xs font-medium uppercase tracking-wide text-slate-500"
                >
                  Password
                </label>
                <div className="relative mt-1.5">
                  <input
                    id="auth-password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    autoComplete={isSignup ? "new-password" : "current-password"}
                    placeholder={isSignup ? "At least 8 characters" : "Your password"}
                    className="w-full rounded-lg border border-slate-300 py-2 pl-3 pr-16 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    className="absolute inset-y-0 right-0 px-3 text-xs font-medium text-slate-500 transition-colors hover:text-slate-800"
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
                {isSignup ? (
                  <p className="mt-1.5 text-xs text-slate-500">
                    Minimum 8 characters. Stored only as a salted hash.
                  </p>
                ) : null}
              </div>

              {error ? (
                <p
                  role="alert"
                  className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"
                >
                  {error}
                </p>
              ) : null}

              <Button type="submit" variant="primary" className="w-full" loading={busy}>
                {isSignup ? "Create account and continue" : "Log in"}
                <IconArrowRight className="h-3.5 w-3.5" />
              </Button>
            </form>

            <div className="mt-5 border-t border-slate-200 pt-4 text-center">
              <p className="text-sm text-slate-600">
                {isSignup ? "Already have an account?" : "New here?"}
              </p>
              <Button
                className="mt-2 w-full"
                onClick={() => switchMode(isSignup ? "login" : "signup")}
              >
                {isSignup ? "Log in instead" : "Create an account"}
              </Button>
            </div>
          </Card>

          {meta ? (
            <p className="mt-4 text-center text-xs text-slate-500">
              <Badge tone="neutral">
                {meta.ai.enabled ? "AI-assisted" : "Deterministic mode"}
              </Badge>{" "}
              <span className="ml-1.5">Works fully offline of any AI provider.</span>
            </p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
