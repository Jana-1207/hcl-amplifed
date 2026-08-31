import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { Spinner, Toast } from "./components/ui";
import { useAppState } from "./state/AppState";
import { useApi, api } from "./api/client";
import { AuthPage } from "./pages/AuthPage";
import { Onboarding } from "./pages/Onboarding";
import { Dashboard } from "./pages/Dashboard";
import { Roadmap } from "./pages/Roadmap";
import { Skills } from "./pages/Skills";
import { Assistant } from "./pages/Assistant";
import { JobMatch } from "./pages/JobMatch";

export default function App() {
  const { user, authReady, learnerId, setLearnerId, toast, dismissToast, revision } =
    useAppState();
  const location = useLocation();

  // The learner header data is shared by every screen, so it is loaded once here.
  const profile = useApi(
    () => (user && learnerId ? api.profile(learnerId) : Promise.resolve(null)),
    [user?.id, learnerId, revision],
  );

  // A learner id can outlive the record it points at - a reset database, or a
  // profile removed elsewhere. Rather than dead-ending on an error screen,
  // drop the stale id and send the user back to onboarding.
  useEffect(() => {
    if (profile.errorStatus === 404) setLearnerId(null);
  }, [profile.errorStatus, setLearnerId]);

  // Hold the first paint until the stored token has been checked, so a
  // returning user never sees the sign-in page flash before their dashboard.
  if (!authReady) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white text-slate-500">
        <span className="flex items-center gap-2 text-sm">
          <Spinner className="h-4 w-4" /> Restoring your session...
        </span>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        <Routes>
          <Route path="/auth" element={<AuthPage />} />
          <Route path="*" element={<Navigate to="/auth" replace state={{ from: location }} />} />
        </Routes>
        {toast ? <Toast message={toast.message} onClose={dismissToast} /> : null}
      </>
    );
  }

  // Signed in, but no profile built yet: the landing / onboarding screen.
  if (!learnerId) {
    return (
      <>
        <Routes>
          <Route path="/start" element={<Onboarding />} />
          <Route path="*" element={<Navigate to="/start" replace />} />
        </Routes>
        {toast ? <Toast message={toast.message} onClose={dismissToast} /> : null}
      </>
    );
  }

  return (
    <>
      <AppShell
        learnerName={profile.data?.learner.name}
        goalTitle={profile.data?.goal_title}
      >
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/roadmap" element={<Roadmap />} />
          <Route path="/skills" element={<Skills />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="/jobs" element={<JobMatch />} />
          <Route path="/auth" element={<Navigate to="/" replace />} />
          <Route path="/start" element={<Navigate to="/" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
      {toast ? (
        <Toast
          onClose={dismissToast}
          message={
            <div>
              <p className="font-medium">{toast.message}</p>
              {toast.changes.length ? (
                <ul className="mt-1 space-y-0.5">
                  {toast.changes.map((change, index) => (
                    <li key={index} className="text-xs opacity-90">
                      {change}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          }
        />
      ) : null}
    </>
  );
}
