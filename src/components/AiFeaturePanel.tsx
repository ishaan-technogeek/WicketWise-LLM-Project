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

type AiFeaturePanelProps = {
  title: string;
  /** The inputs and the submit control for this feature. */
  children: React.ReactNode;
  isPending: boolean;
  /** A genuine result only. Errors live in the hook's `error` and surface as a toast. */
  result?: string | null;
  onSave?: () => void;
  saveLabel?: string;
};

export function AiFeaturePanel({
  title,
  children,
  isPending,
  result,
  onSave,
  saveLabel = "Save",
}: AiFeaturePanelProps) {
  return (
    <Card className="space-y-4">
      <CardHeader>
        <CardTitle asChild>
          <h2>{title}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-4" aria-busy={isPending}>
          {children}
        </div>

        {isPending ? <p className="text-xs text-muted-foreground">{BACKEND_WAKE_HINT}</p> : null}

        {/* Mounted unconditionally so screen readers announce the result when it arrives;
            an aria-live region added at the same time as its content is not announced. The Save
            button stays OUTSIDE the region: announcing a control as part of a live update is
            noise and can mask the end of a long summary. */}
        <div aria-live="polite">
          {result ? <p className="whitespace-pre-wrap">{result}</p> : null}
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
