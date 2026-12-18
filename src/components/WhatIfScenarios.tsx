"use client";

import { useState } from "react";

import { analyzeWhatIf } from "@/app/actions/what-if";
import { truncationNote } from "@/components/AiFeaturePanel";
import { ChatPanel, type ChatMessage } from "@/components/ChatPanel";
import { useDashboardContext } from "@/contexts/dashboard-context";
import { useAiFeature } from "@/hooks/use-ai-feature";
import { QUERY_MIN_LENGTH } from "@/lib/input-limits";

const DISCLAIMER =
  "This is a hypothetical analysis based on past data and trends. It is not a prediction or guarantee of actual outcomes.";

export const WhatIfScenarios = () => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const { addQuery } = useDashboardContext();

  const { run, isPending, error } = useAiFeature({
    action: analyzeWhatIf,
    onSuccess: (data, input) => {
      // One update appending the user turn and the answer together. The old
      // version appended the scenario on submit and then again alongside the
      // answer, so every transcript read user/user/ai (fe-21).
      setMessages((prev) => [
        ...prev,
        { sender: "user", text: input.scenario },
        { sender: "ai", text: data.summary, note: truncationNote(data) ?? undefined },
      ]);
      addQuery({ query: input.scenario, response: data.summary });
    },
  });

  return (
    <ChatPanel
      icon="🔮"
      title="What-If Scenarios"
      messages={messages}
      placeholder="Enter your hypothetical scenario"
      submitLabel="Ask WicketWise"
      isPending={isPending}
      minLength={QUERY_MIN_LENGTH}
      error={error}
      onSubmit={(text) => void run({ scenario: text })}
      // Rendered unconditionally: the disclaimer it replaces came from a
      // `needsDisclaimer` tool whose whole implementation was `return true`,
      // registered as a model-visible tool and also called directly (fe-23).
      footnote={DISCLAIMER}
    />
  );
};
