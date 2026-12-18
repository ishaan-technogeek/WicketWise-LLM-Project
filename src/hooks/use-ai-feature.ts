"use client";

import { useCallback, useEffect, useRef, useState } from "react";

// Imported as the module-level function rather than through `useToast()` on purpose:
// `useToast()` subscribes the caller to the whole toast store, so every feature panel would
// re-render whenever any toast opens or closes (rerender-defer-reads).
import { toast } from "@/hooks/use-toast";
import type { ActionResult } from "@/lib/action-result";
import { getErrorMessage } from "@/lib/utils";

// Declared in @/lib/action-result, a module with no directive and no imports, because the server
// action layer needs the same type and must not reach into a "use client" module for it. Re-exported
// here so the frozen WP5 interface (`ActionResult` from this module) still holds.
export type { ActionResult } from "@/lib/action-result";

type UseAiFeatureOptions<TIn, TOut> = {
  action: (input: TIn) => Promise<ActionResult<TOut>>;
  onSuccess?: (data: TOut, input: TIn) => void;
};

type UseAiFeatureResult<TIn, TOut> = {
  /** Never throws: failures land in `error` and a destructive toast. */
  run: (input: TIn) => Promise<void>;
  isPending: boolean;
  error: string | null;
  data: TOut | null;
  reset: () => void;
};

/**
 * One submit/pending/error/toast lifecycle shared by every AI feature (fe-5, fe-6).
 *
 * `isPending` is a plain `useState` boolean, deliberately not a React transition: react is
 * pinned at 18.3.1, where `startTransition` stops tracking work after the first `await`, so the
 * flag would flip back to false immediately and never cover the LLM round trip (see plan:
 * "STAY ON REACT 18").
 */
export function useAiFeature<TIn, TOut>(
  opts: UseAiFeatureOptions<TIn, TOut>,
): UseAiFeatureResult<TIn, TOut> {
  const [isPending, setIsPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<TOut | null>(null);

  // Keeps `run` stable even when callers pass inline closures, which they all do
  // (advanced-event-handler-refs). React 18 has no useEffectEvent, so a ref synced after every
  // commit is the available equivalent; `run` is only ever called from an event handler, which
  // is always after the commit.
  const optsRef = useRef(opts);
  useEffect(() => {
    optsRef.current = opts;
  });

  const run = useCallback(async (input: TIn) => {
    setError(null);
    // Drop the previous result before the new request so a stale result can never be saved
    // under new inputs (fe-19).
    setData(null);
    setIsPending(true);
    try {
      const result = await optsRef.current.action(input);
      if (result.ok) {
        setData(result.data);
        optsRef.current.onSuccess?.(result.data, input);
      } else {
        setError(result.message);
        toast({ variant: "destructive", title: "Error", description: result.message });
      }
    } catch (e: unknown) {
      const message = getErrorMessage(e);
      setError(message);
      toast({ variant: "destructive", title: "Error", description: message });
    } finally {
      setIsPending(false);
    }
  }, []);

  const reset = useCallback(() => {
    setError(null);
    setData(null);
  }, []);

  return { run, isPending, error, data, reset };
}
