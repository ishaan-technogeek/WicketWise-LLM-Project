"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * The backend runs on a free tier that sleeps after 15 minutes of inactivity and takes about a
 * minute to wake, so the first request of a session can look like a hang. Both shared panels
 * show this while a request is in flight.
 */
export const BACKEND_WAKE_HINT =
  "Waking the analysis service - the first request after a quiet spell can take up to a minute.";

/**
 * Copy for a result the backend built from a capped row set.
 *
 * The backend sets `truncated` exactly when its row cap discarded rows, and both panels say so:
 * a confident paragraph derived from a partial result set reads identically to one derived from
 * the whole dataset, so the only place that difference can be reported is here.
 *
 * @returns The note, or null when the answer covers everything that matched.
 */
export function truncationNote(
  result: { rowCount: number; truncated: boolean } | null | undefined,
): string | null {
  if (!result?.truncated) {
    return null;
  }
  return `Based on the first ${result.rowCount} matching rows - more rows matched than the analysis could read.`;
}

type AiFeaturePanelProps = {
  title: string;
  /** Decorative glyph shown before the title and hidden from assistive technology. */
  icon?: string;
  /** The inputs and the submit control for this feature. */
  children: React.ReactNode;
  isPending: boolean;
  /** A genuine result only. Failures arrive in `error`. */
  result?: string | null;
  /** Qualifies the result, e.g. the row cap note from {@link truncationNote}. */
  note?: string | null;
  /**
   * The last failure, straight from useAiFeature. Rendered as a persistent alert: the hook's
   * toast auto-dismisses after 5s, which is no use at all on a request the panel itself warns
   * can take 90s, because the user who looked away comes back to a panel that looks untouched.
   */
  error?: string | null;
  onSave?: () => void;
  saveLabel?: string;
};

export function AiFeaturePanel({
  title,
  icon,
  children,
  isPending,
  result,
  note,
  error,
  onSave,
  saveLabel = "Save",
}: AiFeaturePanelProps) {
  return (
    <Card className="space-y-4">
      <CardHeader>
        <CardTitle asChild>
          <h2>
            {/* aria-hidden so the emoji is not read out as part of the heading name. */}
            {icon ? <span aria-hidden="true">{icon} </span> : null}
            {title}
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-4" aria-busy={isPending}>
          {children}
        </div>

        {isPending ? <p className="text-xs text-muted-foreground">{BACKEND_WAKE_HINT}</p> : null}

        {/* role="alert" rather than a second aria-live region: a failed request is worth
            interrupting for, and unlike the toast this stays on screen until the next attempt
            clears it (the hook clears `error` at the start of every run). */}
        {error ? (
          <p
            role="alert"
            className="rounded-md bg-destructive p-3 text-sm text-destructive-foreground"
          >
            {error}
          </p>
        ) : null}

        {/* Mounted unconditionally so screen readers announce the result when it arrives;
            an aria-live region added at the same time as its content is not announced. The Save
            button stays OUTSIDE the region: announcing a control as part of a live update is
            noise and can mask the end of a long summary. */}
        <div aria-live="polite">
          {result ? <p className="whitespace-pre-wrap">{result}</p> : null}
          {result && note ? <p className="mt-2 text-xs text-muted-foreground">{note}</p> : null}
        </div>

        {result && onSave ? (
          <Button variant="secondary" onClick={onSave}>
            {saveLabel}
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}
