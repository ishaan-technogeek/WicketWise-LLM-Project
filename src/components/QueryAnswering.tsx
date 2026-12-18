"use client";

import { useState } from "react";

import { answerQuery } from "@/app/actions/query";
import { truncationNote } from "@/components/AiFeaturePanel";
import { ChatPanel, type ChatMessage } from "@/components/ChatPanel";
import { useDashboardContext } from "@/contexts/dashboard-context";
import { useAiFeature } from "@/hooks/use-ai-feature";
import { QUERY_MIN_LENGTH } from "@/lib/input-limits";

export const QueryAnswering = () => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const { addQuery } = useDashboardContext();

  const { run, isPending, error } = useAiFeature({
    action: answerQuery,
    onSuccess: (data, input) => {
      // Both turns in one update, per ChatPanel's contract: an appended
      // sender:"ai" message is what tells the panel to clear the input, so a
      // failure must append nothing and leave the question in the box (fe-16).
      // The panel shows the question and a pending bubble from its own state
      // while the request is in flight, so the wait is never a blank transcript.
      setMessages((prev) => [
        ...prev,
        { sender: "user", text: input.query },
        { sender: "ai", text: data.summary, note: truncationNote(data) ?? undefined },
      ]);
      addQuery({ query: input.query, response: data.summary });
    },
  });

  return (
    <ChatPanel
      icon="💬"
      title="Query Answering"
      messages={messages}
      placeholder="Ask a cricket question..."
      submitLabel="Ask"
      isPending={isPending}
      minLength={QUERY_MIN_LENGTH}
      error={error}
      onSubmit={(text) => void run({ query: text })}
    />
  );
};
