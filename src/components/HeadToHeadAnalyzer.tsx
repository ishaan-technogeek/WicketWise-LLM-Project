"use client";

import { useId, useState } from "react";

import { analyzeHeadToHead } from "@/app/actions/h2h";
import { AiFeaturePanel, truncationNote } from "@/components/AiFeaturePanel";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useDashboardContext } from "@/contexts/dashboard-context";
import { useAiFeature } from "@/hooks/use-ai-feature";
import { toast } from "@/hooks/use-toast";
import { ENTITY_MIN_LENGTH } from "@/lib/input-limits";

type CompareBy = "player" | "team";

// The stored values are the backend's own `compare_by` literals, so nothing has
// to translate a UI label into a wire value on submit.
const COMPARE_OPTIONS: { value: CompareBy; label: string }[] = [
  { value: "player", label: "Player vs Player" },
  { value: "team", label: "Team vs Team" },
];

export const HeadToHeadAnalyzer = () => {
  const [compareBy, setCompareBy] = useState<CompareBy>("player");
  const [entity1, setEntity1] = useState("");
  const [entity2, setEntity2] = useState("");
  // What the displayed comparison is actually about, captured on success.
  const [resultFor, setResultFor] = useState("");
  const { addInsight } = useDashboardContext();
  const compareById = useId();
  const entity1Id = useId();
  const entity2Id = useId();
  const hintId = useId();

  const { run, isPending, error, data, reset } = useAiFeature({
    action: analyzeHeadToHead,
    onSuccess: (_data, input) => setResultFor(`${input.entity1} vs ${input.entity2}`),
  });

  // Collapsed the same way the action and the backend collapse it (see
  // src/app/actions/shared.ts), so the saved comparison names the entities the
  // way they were sent.
  const first = entity1.trim().replace(/\s+/g, " ");
  const second = entity2.trim().replace(/\s+/g, " ");

  const handleSave = () => {
    if (!data) {
      return;
    }
    addInsight({ type: "comparison", query: resultFor, result: data.summary });
    toast({ title: "Comparison saved", description: "Saved to your past insights." });
  };

  return (
    <AiFeaturePanel
      icon="⚔️"
      title="Head-to-Head Analyzer"
      isPending={isPending}
      result={data?.summary ?? null}
      note={truncationNote(data)}
      error={error}
      onSave={handleSave}
      saveLabel="Save Comparison"
    >
      <div className="space-y-2">
        <Label htmlFor={compareById}>Compare by</Label>
        {/* Switching player/team invalidates the comparison on screen - it answers the other
            question - so the result and any error are dropped with the hook's reset(). */}
        <Select
          value={compareBy}
          onValueChange={(value) => {
            setCompareBy(value as CompareBy);
            reset();
          }}
        >
          {/* id on the trigger, which is the focusable control the label names. */}
          <SelectTrigger id={compareById}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {COMPARE_OPTIONS.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor={entity1Id}>{compareBy === "team" ? "Team 1" : "Player 1"}</Label>
          <Input
            id={entity1Id}
            value={entity1}
            placeholder={compareBy === "team" ? "e.g. Mumbai Indians" : "e.g. Virat Kohli"}
            aria-describedby={hintId}
            onChange={(e) => setEntity1(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor={entity2Id}>{compareBy === "team" ? "Team 2" : "Player 2"}</Label>
          <Input
            id={entity2Id}
            value={entity2}
            placeholder={compareBy === "team" ? "e.g. Chennai Super Kings" : "e.g. Rohit Sharma"}
            aria-describedby={hintId}
            onChange={(e) => setEntity2(e.target.value)}
          />
        </div>
      </div>

      <p id={hintId} className="text-xs text-muted-foreground">
        Enter at least {ENTITY_MIN_LENGTH} characters per name.
      </p>

      {/* Guarded against the same minimum the server schema enforces, so a
          one-character name cannot spend a round trip on a rejection. */}
      <Button
        onClick={() => void run({ entity1: first, entity2: second, compareBy })}
        disabled={
          isPending || first.length < ENTITY_MIN_LENGTH || second.length < ENTITY_MIN_LENGTH
        }
      >
        {isPending ? "Comparing..." : "Compare Entities"}
      </Button>
    </AiFeaturePanel>
  );
};
