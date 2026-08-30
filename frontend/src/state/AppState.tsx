/**
 * Global app state: which learner is active, service metadata, and the
 * cross-screen "your plan changed" signal.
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
import { api } from "../api/client";
import type { Meta, Revision } from "../api/types";

const STORAGE_KEY = "learnpath.learnerId";

interface AppState {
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
  const [learnerId, setLearnerIdState] = useState<string | null>(() => {
    try {
      return window.localStorage.getItem(STORAGE_KEY);
    } catch {
      return null;
    }
  });
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [toast, setToast] = useState<{ message: string; changes: string[] } | null>(null);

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

  const setLearnerId = useCallback((id: string | null) => {
    setLearnerIdState(id);
    try {
      if (id) window.localStorage.setItem(STORAGE_KEY, id);
      else window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* private mode - the app still works, it just will not resume */
    }
    setRevision((n) => n + 1);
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
      learnerId,
      setLearnerId,
      meta,
      metaError,
      revision,
      notifyAdaptation,
      toast,
      dismissToast: () => setToast(null),
    }),
    [learnerId, setLearnerId, meta, metaError, revision, notifyAdaptation, toast],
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
