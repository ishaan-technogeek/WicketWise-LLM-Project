"use client";

import { useId, useState } from "react";

import { generateSummary } from "@/app/actions/summary";
import { AiFeaturePanel, truncationNote } from "@/components/AiFeaturePanel";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useDashboardContext } from "@/contexts/dashboard-context";
import { useAiFeature } from "@/hooks/use-ai-feature";
// The module-level toast, not useToast(): subscribing to the toast store would
// re-render this panel whenever any toast opens or closes (rerender-defer-reads).
import { toast } from "@/hooks/use-toast";
// /summary takes the backend's `query` field, so this input carries the query
// bound (3), not the entity bound - see src/app/actions/summary.ts.
import { QUERY_MIN_LENGTH } from "@/lib/input-limits";

export const GenerateSummary = () => {
  const [prompt, setPrompt] = useState("");
  // The entity the current result actually describes. Saving uses this rather
  // than `prompt`, so editing the box after a result arrives cannot file the
  // summary under a name it never answered.
  const [resultFor, setResultFor] = useState("");
  const { addInsight } = useDashboardContext();
  const promptId = useId();
  const hintId = useId();

  const { run, isPending, error, data } = useAiFeature({
    action: generateSummary,
    onSuccess: (_data, input) => setResultFor(input.entityName),
  });

  // Whitespace is collapsed the same way the action and the backend collapse it
  // (see src/app/actions/shared.ts), so the entity saved into history reads
  // exactly as the question that was asked.
  const trimmed = prompt.trim().replace(/\s+/g, " ");

  const handleSave = () => {
    if (!data) {
      return;
    }
    // `data` is only ever a genuine result - the hook keeps errors in its own
    // state and clears `data` at the start of every run - so an error string
    // can no longer be saved as an insight (fe-19).
    addInsight({ type: "summary", query: resultFor, result: data.summary });
    toast({ title: "Summary saved", description: "Saved to your past insights." });
  };

  return (
    <AiFeaturePanel
      icon="📊"
      title="Generate Summary"
      isPending={isPending}
      result={data?.summary ?? null}
      note={truncationNote(data)}
      error={error}
      onSave={handleSave}
      saveLabel="Save Summary"
    >
      <div className="space-y-2">
        <Label htmlFor={promptId}>Player or team name</Label>
        <Textarea
          id={promptId}
          placeholder="e.g. Virat Kohli"
          value={prompt}
          aria-describedby={hintId}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <p id={hintId} className="text-xs text-muted-foreground">
          Enter at least {QUERY_MIN_LENGTH} characters.
        </p>
      </div>
      {/* Guards on the trimmed value against the same minimum the server schema
          enforces, instead of spending the slowest pipeline in the app on input
          it can already see will be rejected (fe-19). */}
      <Button
        onClick={() => void run({ entityName: trimmed })}
        disabled={isPending || trimmed.length < QUERY_MIN_LENGTH}
      >
        {isPending ? "Generating..." : "Generate Summary"}
      </Button>
    </AiFeaturePanel>
  );
};
