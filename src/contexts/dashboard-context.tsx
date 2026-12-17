"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

export type Insight = {
  type: string;
  query: string;
  result: string;
};

export type Query = {
  query: string;
  response: string;
};

type DashboardContextType = {
  insights: Insight[];
  queries: Query[];
  /** False until the mount effect has read localStorage, so lists can avoid claiming "nothing saved". */
  hydrated: boolean;
  addInsight: (insight: Insight) => void;
  addQuery: (query: Query) => void;
  clearHistory: () => void;
};

const DashboardContext = createContext<DashboardContextType | undefined>(undefined);

// Versioned keys (client-localstorage-schema): a future shape change bumps the suffix instead of
// feeding the old shape to JSON.parse.
const INSIGHTS_STORAGE_KEY = "wicketwise:insights:v1";
const QUERIES_STORAGE_KEY = "wicketwise:queries:v1";

function isInsight(value: unknown): value is Insight {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.type === "string" &&
    typeof candidate.query === "string" &&
    typeof candidate.result === "string"
  );
}

function isQuery(value: unknown): value is Query {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return typeof candidate.query === "string" && typeof candidate.response === "string";
}

/**
 * Every read is guarded: getItem throws in Safari private browsing, JSON.parse throws on a
 * truncated value, and a stored literal `null` parses to a non-array. All three used to run in
 * the render phase with no error boundary, which white-screened the dashboard permanently (fe-2).
 */
function readStoredArray<T>(key: string, isItem: (value: unknown) => value is T): T[] {
  try {
    const stored = window.localStorage.getItem(key);
    if (!stored) {
      return [];
    }
    const parsed: unknown = JSON.parse(stored);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(isItem);
  } catch {
    return [];
  }
}

function writeStoredArray(key: string, value: unknown[]): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Quota exceeded or storage disabled: history is a convenience, never block the UI for it.
  }
}

export const DashboardProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Starts empty on both server and client, so the hydration pass cannot diverge
  // (rendering-hydration-no-flicker); storage is read in the mount effect below.
  const [insights, setInsights] = useState<Insight[]>([]);
  const [queries, setQueries] = useState<Query[]>([]);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setInsights(readStoredArray(INSIGHTS_STORAGE_KEY, isInsight));
    setQueries(readStoredArray(QUERIES_STORAGE_KEY, isQuery));
    setHydrated(true);
  }, []);

  useEffect(() => {
    // Skip the pre-hydration write, otherwise the initial [] clobbers stored history.
    if (!hydrated) {
      return;
    }
    writeStoredArray(INSIGHTS_STORAGE_KEY, insights);
  }, [hydrated, insights]);

  useEffect(() => {
    if (!hydrated) {
      return;
    }
    writeStoredArray(QUERIES_STORAGE_KEY, queries);
  }, [hydrated, queries]);

  // Functional updates keep these stable with empty deps (rerender-functional-setstate).
  const addInsight = useCallback((insight: Insight) => {
    setInsights((prev) => [...prev, insight]);
  }, []);

  const addQuery = useCallback((query: Query) => {
    setQueries((prev) => [...prev, query]);
  }, []);

  /**
   * Called on logout so the next person at a shared machine cannot read this history (fe-15).
   * Emptying the state is all that is needed: the write effects above persist the empty arrays,
   * so both keys end up as "[]". Calling removeItem here as well would be dead code - the write
   * effects re-create the keys on the very same state change.
   */
  const clearHistory = useCallback(() => {
    setInsights([]);
    setQueries([]);
  }, []);

  const value = useMemo<DashboardContextType>(
    () => ({ insights, queries, hydrated, addInsight, addQuery, clearHistory }),
    [insights, queries, hydrated, addInsight, addQuery, clearHistory],
  );

  return <DashboardContext.Provider value={value}>{children}</DashboardContext.Provider>;
};

export const useDashboardContext = () => {
  const context = useContext(DashboardContext);
  if (!context) {
    throw new Error("useDashboardContext must be used within a DashboardProvider");
  }
  return context;
};
