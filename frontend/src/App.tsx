import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { Toast } from "./components/ui";
import { useAppState } from "./state/AppState";
import { useApi, api } from "./api/client";
import { Onboarding } from "./pages/Onboarding";
import { Dashboard } from "./pages/Dashboard";
import { Roadmap } from "./pages/Roadmap";
import { Skills } from "./pages/Skills";
import { Assistant } from "./pages/Assistant";
import { JobMatch } from "./pages/JobMatch";

export default function App() {
  const { learnerId, setLearnerId, toast, dismissToast, revision } = useAppState();
  const location = useLocation();

  // The learner header data is shared by every screen, so it is loaded once here.
  const profile = useApi(
    () => (learnerId ? api.profile(learnerId) : Promise.resolve(null)),
    [learnerId, revision],
  );

  // A learner id can outlive the record it points at - a reset database, or a
  // profile removed elsewhere. Rather than dead-ending on an error screen,
  // drop the stale id and send the user back to onboarding.
  useEffect(() => {
    if (profile.errorStatus === 404) setLearnerId(null);
  }, [profile.errorStatus, setLearnerId]);

  if (!learnerId) {
    return (
      <>
        <Routes>
          <Route path="/start" element={<Onboarding />} />
          <Route path="*" element={<Navigate to="/start" replace state={{ from: location }} />} />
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
