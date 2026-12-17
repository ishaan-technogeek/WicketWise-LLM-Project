"use client";

import { type FormEvent, useEffect, useId, useRef, useState } from "react";

import { BACKEND_WAKE_HINT } from "@/components/AiFeaturePanel";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export type ChatMessage = { sender: "user" | "ai"; text: string };

type ChatPanelProps = {
  title: string;
  messages: ChatMessage[];
  placeholder: string;
  submitLabel: string;
  isPending: boolean;
  /**
   * Called with the trimmed text. The panel clears its input only once the number of
   * sender:"ai" messages grows, so the question survives a failed request (fe-16).
   *
   * Contract for callers: on success append the user bubble and the answer in one setMessages
   * call. On failure append NOTHING - a sender:"ai" message IS the clear-input signal, so
   * pushing an error bubble would wipe the question the user needs to retry. Render the hook's
   * `error` outside `messages` instead (the hook already raises a destructive toast).
   */
  onSubmit: (text: string) => void;
  footnote?: string;
};

export function ChatPanel({
  title,
  messages,
  placeholder,
  submitLabel,
  isPending,
  onSubmit,
  footnote,
}: ChatPanelProps) {
  const [value, setValue] = useState("");
  const inputId = useId();
  const bottomRef = useRef<HTMLDivElement>(null);
  // Number of answers already in the transcript when the last submit happened, or null when
  // nothing is awaiting an answer.
  const awaitingAfterAiCountRef = useRef<number | null>(null);

  const aiCount = messages.reduce((total, message) => total + (message.sender === "ai" ? 1 : 0), 0);

  // Primitive dependency so this only runs when the transcript actually grows
  // (rerender-dependencies).
  useEffect(() => {
    if (messages.length === 0) {
      return;
    }
    bottomRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length]);

  // Clear the input only once an answer has landed. A failed request adds no answer, so the
  // user's question survives in the box and can be retried (fe-16). Counting answers rather than
  // total messages keeps this correct even when the parent appends the user's own bubble
  // immediately on submit.
  useEffect(() => {
    if (awaitingAfterAiCountRef.current === null || aiCount <= awaitingAfterAiCountRef.current) {
      return;
    }
    awaitingAfterAiCountRef.current = null;
    setValue("");
  }, [aiCount]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const text = value.trim();
    if (!text) {
      return;
    }
    awaitingAfterAiCountRef.current = aiCount;
    onSubmit(text);
  };

  return (
    <Card className="space-y-4">
      <CardHeader>
        <CardTitle asChild>
          <h2>{title}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* flex + flex-col so the bubbles' self-end/self-start actually align them: those are
            cross-axis utilities and did nothing on the previous block container. */}
        <div
          role="log"
          aria-live="polite"
          aria-relevant="additions"
          aria-busy={isPending}
          className="flex h-64 flex-col space-y-2 overflow-y-auto"
        >
          {messages.map((message, index) => (
            <div
              key={index}
              className={`max-w-[85%] whitespace-pre-wrap rounded-md p-2 ${
                message.sender === "user"
                  ? "self-end bg-secondary text-secondary-foreground"
                  : "self-start bg-muted text-muted-foreground"
              }`}
            >
              <span className="sr-only">
                {message.sender === "user" ? "You: " : "WicketWise: "}
              </span>
              {message.text}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        <form className="flex space-x-2" onSubmit={handleSubmit}>
          <Label htmlFor={inputId} className="sr-only">
            {placeholder}
          </Label>
          <Input
            id={inputId}
            placeholder={placeholder}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button type="submit" disabled={isPending}>
            {isPending ? "Asking..." : submitLabel}
          </Button>
        </form>

        {isPending ? <p className="text-xs text-muted-foreground">{BACKEND_WAKE_HINT}</p> : null}

        {footnote ? <p className="mt-4 text-xs text-muted-foreground">{footnote}</p> : null}
      </CardContent>
    </Card>
  );
}
