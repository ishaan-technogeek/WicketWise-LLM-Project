"use client";

import { type FormEvent, useEffect, useId, useRef, useState } from "react";

import { BACKEND_WAKE_HINT } from "@/components/AiFeaturePanel";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export type ChatMessage = {
  sender: "user" | "ai";
  text: string;
  /** Qualifies an answer, e.g. the row cap note from `truncationNote`. */
  note?: string;
};

type ChatPanelProps = {
  title: string;
  /** Decorative glyph shown before the title and hidden from assistive technology. */
  icon?: string;
  messages: ChatMessage[];
  placeholder: string;
  submitLabel: string;
  isPending: boolean;
  /** Shortest text worth sending, i.e. the server-side minimum for this field. */
  minLength?: number;
  /**
   * The last failure, straight from useAiFeature. Rendered as a persistent alert below the
   * input rather than only as the hook's 5s toast, which is gone long before a 90s cold start
   * finishes failing.
   */
  error?: string | null;
  /**
   * Called with the trimmed text. The panel clears its input only once the number of
   * sender:"ai" messages grows, so the question survives a failed request (fe-16).
   *
   * Contract for callers: on success append the user bubble and the answer in one setMessages
   * call. On failure append NOTHING - a sender:"ai" message IS the clear-input signal, so
   * pushing an error bubble would wipe the question the user needs to retry, and `error` is
   * already rendered for them. While the request is in flight the panel shows the question and
   * a pending bubble from its own state, so the transcript is never blank during the wait and a
   * failure leaves no orphan turn behind to be re-sent on the retry.
   */
  onSubmit: (text: string) => void;
  footnote?: string;
};

export function ChatPanel({
  title,
  icon,
  messages,
  placeholder,
  submitLabel,
  isPending,
  minLength = 1,
  error,
  onSubmit,
  footnote,
}: ChatPanelProps) {
  const [value, setValue] = useState("");
  // The question of the in-flight request. Rendered only while `isPending`, so the real turns
  // and this placeholder swap in the same commit - no frame can show both - and a failure
  // retires it without leaving an orphan turn in the parent's transcript to be re-sent on the
  // retry. Not derived from `value`, which the user may edit during the wait.
  const [pendingText, setPendingText] = useState("");
  const inputId = useId();
  const hintId = useId();
  const bottomRef = useRef<HTMLDivElement>(null);
  // Number of answers already in the transcript when the last submit happened, or null when
  // nothing is awaiting an answer.
  const awaitingAfterAiCountRef = useRef<number | null>(null);

  const aiCount = messages.reduce((total, message) => total + (message.sender === "ai" ? 1 : 0), 0);
  const trimmed = value.trim();
  const canSubmit = trimmed.length >= minLength;
  const showPendingTurn = isPending && pendingText !== "";

  // Primitive dependencies so this only runs when the transcript actually grows
  // (rerender-dependencies).
  useEffect(() => {
    if (messages.length === 0 && !isPending) {
      return;
    }
    bottomRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length, isPending]);

  // Clear the input only once an answer has landed. A failed request adds no answer, so the
  // user's question survives in the box and can be retried (fe-16). Counting answers rather than
  // total messages keeps this correct even though the panel shows a turn of its own while the
  // request is in flight.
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
    if (text.length < minLength) {
      return;
    }
    awaitingAfterAiCountRef.current = aiCount;
    setPendingText(text);
    onSubmit(text);
  };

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
        {/* flex + flex-col so the bubbles' self-end/self-start actually align them: those are
            cross-axis utilities and did nothing on the previous block container.
            tabIndex={0} because the region scrolls: without it a keyboard-only user cannot
            reach, let alone scroll, a transcript taller than 256px (WCAG 2.1.1). It therefore
            needs a name and a visible focus ring of its own. */}
        <div
          role="log"
          aria-live="polite"
          aria-relevant="additions"
          aria-busy={isPending}
          aria-label={`${title} transcript`}
          tabIndex={0}
          className="flex h-64 flex-col space-y-2 overflow-y-auto rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {messages.map((message, index) => (
            <Bubble key={index} sender={message.sender} note={message.note}>
              {message.text}
            </Bubble>
          ))}
          {showPendingTurn ? (
            <>
              <Bubble sender="user">{pendingText}</Bubble>
              <Bubble sender="ai">Thinking...</Bubble>
            </>
          ) : null}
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
            aria-describedby={minLength > 1 ? hintId : undefined}
            onChange={(e) => setValue(e.target.value)}
          />
          {/* Also disabled below the server-side minimum, so a two-character question cannot
              spend a round trip on a rejection the panel can see coming (the hint below says
              why the button is inert). */}
          <Button type="submit" disabled={isPending || !canSubmit}>
            {isPending ? "Asking..." : submitLabel}
          </Button>
        </form>

        {minLength > 1 ? (
          <p id={hintId} className="text-xs text-muted-foreground">
            Enter at least {minLength} characters.
          </p>
        ) : null}

        {isPending ? <p className="text-xs text-muted-foreground">{BACKEND_WAKE_HINT}</p> : null}

        {/* Persistent and role="alert": the hook's toast is gone in 5s, and this panel's own
            copy warns the request can take a minute. Cleared on the next attempt, because the
            hook clears `error` at the start of every run. */}
        {error ? (
          <p
            role="alert"
            className="rounded-md bg-destructive p-3 text-sm text-destructive-foreground"
          >
            {error}
          </p>
        ) : null}

        {footnote ? <p className="mt-4 text-xs text-muted-foreground">{footnote}</p> : null}
      </CardContent>
    </Card>
  );
}

/** One transcript turn. `text-foreground`, not `text-muted-foreground`: the answer is the app. */
function Bubble({
  sender,
  note,
  children,
}: {
  sender: ChatMessage["sender"];
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={`max-w-[85%] whitespace-pre-wrap rounded-md p-2 ${
        sender === "user"
          ? "self-end bg-secondary text-secondary-foreground"
          : "self-start bg-muted text-foreground"
      }`}
    >
      <span className="sr-only">{sender === "user" ? "You: " : "WicketWise: "}</span>
      {children}
      {note ? <span className="mt-1 block text-xs text-muted-foreground">{note}</span> : null}
    </div>
  );
}
