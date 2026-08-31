/**
 * Global app state: the signed-in session, which learner is active, service
 * metadata, and the cross-screen "your plan changed" signal.
 *
 * Adaptation can be triggered from several screens (assessment, feedback
 * buttons, the assistant). Whenever it happens we bump `revision`, which every
 * data-loading screen depends on, so the whole app re-reads the new plan.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, setAuthToken, setUnauthorizedHandler } from "../api/client";
import type { AuthResult, Meta, Revision, User } from "../api/types";

const TOKEN_KEY = "learnpath.token";
const LEARNER_KEY = "learnpath.learnerId";

function readStored(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStored(key: string, value: string | null): void {
  try {
    if (value) window.localStorage.setItem(key, value);
    else window.localStorage.removeItem(key);
  } catch {
    /* private mode - the app still works, it just will not resume */
  }
}

interface AppState {
  /** null until the stored token has been checked against the server. */
  user: User | null;
  authReady: boolean;
  signIn: (result: AuthResult) => void;
  signOut: () => void;

  learnerId: string | null;
  setLearnerId: (id: string | null) => void;

  meta: Meta | null;
  metaError: string | null;
  /** Increments whenever the learning plan changes; use it as a dependency. */
  revision: number;
  notifyAdaptation: (headline: string, revision?: Revision | null) => void;
  toast: { message: string; changes: string[] } | null;
  dismissToast: () => void;
}

const Context = createContext<AppState | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  // Seed the client with the stored token before the first request goes out.
  const [token, setToken] = useState<string | null>(() => {
    const stored = readStored(TOKEN_KEY);
    setAuthToken(stored);
    return stored;
  });
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [learnerId, setLearnerIdState] = useState<string | null>(() => readStored(LEARNER_KEY));
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [toast, setToast] = useState<{ message: string; changes: string[] } | null>(null);

  const setLearnerId = useCallback((id: string | null) => {
    setLearnerIdState(id);
    writeStored(LEARNER_KEY, id);
    setRevision((n) => n + 1);
  }, []);

  const signOut = useCallback(() => {
    setAuthToken(null);
    setToken(null);
    setUser(null);
    setLearnerIdState(null);
    writeStored(TOKEN_KEY, null);
    writeStored(LEARNER_KEY, null);
    setRevision((n) => n + 1);
  }, []);

  const signIn = useCallback(
    (result: AuthResult) => {
      setAuthToken(result.token);
      setToken(result.token);
      setUser(result.user);
      writeStored(TOKEN_KEY, result.token);
      // A returning account already has a profile, so skip onboarding.
      setLearnerIdState(result.learner_id);
      writeStored(LEARNER_KEY, result.learner_id);
      setAuthReady(true);
      setRevision((n) => n + 1);
    },
    [],
  );

  // Any 401 from the API means the stored token is no longer good.
  useEffect(() => {
    setUnauthorizedHandler(() => signOut());
    return () => setUnauthorizedHandler(null);
  }, [signOut]);

  // Validate a restored token once on boot, and recover the account's profile.
  useEffect(() => {
    if (!token) {
      setAuthReady(true);
      return;
    }
    let cancelled = false;
    api
      .session()
      .then((info) => {
        if (cancelled) return;
        setUser(info.user);
        if (info.learner_id) {
          setLearnerIdState(info.learner_id);
          writeStored(LEARNER_KEY, info.learner_id);
        }
      })
      .catch(() => {
        // signOut already ran via the 401 handler; nothing more to do.
      })
      .finally(() => {
        if (!cancelled) setAuthReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  useEffect(() => {
    let cancelled = false;
    api
      .meta()
      .then((value) => {
        if (!cancelled) setMeta(value);
      })
      .catch((error: Error) => {
        if (!cancelled) setMetaError(error.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const notifyAdaptation = useCallback((headline: string, rev?: Revision | null) => {
    setRevision((n) => n + 1);
    setToast({
      message: headline,
      changes: (rev?.changes ?? []).map((change) => change.detail).slice(0, 4),
    });
  }, []);

  const value = useMemo<AppState>(
    () => ({
      user,
      authReady,
      signIn,
      signOut,
      learnerId,
      setLearnerId,
      meta,
      metaError,
      revision,
      notifyAdaptation,
      toast,
      dismissToast: () => setToast(null),
    }),
    [
      user,
      authReady,
      signIn,
      signOut,
      learnerId,
      setLearnerId,
      meta,
      metaError,
      revision,
      notifyAdaptation,
      toast,
    ],
  );

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useAppState(): AppState {
  const context = useContext(Context);
  if (!context) throw new Error("useAppState must be used inside AppStateProvider");
  return context;
}

/** Convenience for screens that require an active learner. */
export function useLearnerId(): string {
  const { learnerId } = useAppState();
  if (!learnerId) throw new Error("No active learner");
  return learnerId;
}
