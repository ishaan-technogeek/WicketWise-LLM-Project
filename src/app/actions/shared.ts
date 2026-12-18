// Deliberately NOT a "use server" module: it exports schemas, types and
// helpers. Every export of a "use server" file is published as a callable POST
// endpoint and must be an async function, so shared values live here and the
// four action files stay down to one async export each (fe-3).

import { headers } from "next/headers";
import { z, type ZodType } from "zod";

import type { ActionResult } from "@/lib/action-result";
import {
  BackendError,
  INVALID_RESPONSE_CODE,
  NOT_CONFIGURED_CODE,
  TIMEOUT_CODE,
  UNREACHABLE_CODE,
  answerSchema,
  postToBackend,
} from "@/lib/backend";
import {
  ENTITY_MAX_LENGTH,
  ENTITY_MIN_LENGTH,
  QUERY_MAX_LENGTH,
  QUERY_MIN_LENGTH,
} from "@/lib/input-limits";

/**
 * Every analysis endpoint answers with prose over a row set the backend may have
 * capped, so every action resolves to this.
 *
 * `truncated` and `rowCount` are carried through rather than parsed and
 * dropped: the backend sets `truncated` precisely when its row cap discarded
 * rows, and a confident answer derived from a partial result set has to say so.
 */
export type SummaryResult = ActionResult<{
  summary: string;
  rowCount: number;
  truncated: boolean;
}>;

/** Every Cf/Cc/Cs/Co/Cn code point, i.e. exactly `_CONTROL_CATEGORIES` in schemas.py. */
const CONTROL_CHARACTERS = /\p{C}/gu;

/**
 * Mirrors `_clean_text` in python_backend/schemas.py: collapse whitespace runs
 * and then drop control characters, so user input is measured and sent the way
 * the backend will store it instead of being rejected there with a 422 this
 * layer would then have to translate back into something a user can act on.
 *
 * Order matters and matches the backend's: whitespace is collapsed FIRST, so a
 * newline or tab becomes a space (and keeps words apart) rather than being
 * deleted as the Cc character it technically is. What is left afterwards -
 * U+200B, U+00AD, U+200D, U+0001 and friends, which arrive by the dozen in text
 * pasted from a web page or a word processor - the backend refuses outright, so
 * it is removed here. Stripping rather than rejecting is deliberate: the user
 * cannot see these characters, so "please remove the invisible character" is
 * not an instruction anyone can follow.
 */
function cleanText(value: unknown): unknown {
  if (typeof value !== "string") {
    return value;
  }
  return value.trim().split(/\s+/).join(" ").replace(CONTROL_CHARACTERS, "");
}

const TEXT_REQUIRED = "Please enter some text.";

/**
 * The 3-500 character bound on `python_backend.schemas.QueryText`, enforced
 * here so the user sees a sentence about their input rather than a 422. The
 * bounds come from @/lib/input-limits so the submit controls guard on the same
 * numbers.
 */
export const queryText = z.preprocess(
  cleanText,
  // `error` covers a caller that omits the field entirely as well as one that
  // sends a non-string, so even a malformed direct call to this public endpoint
  // gets readable copy rather than Zod's "Invalid input".
  z
    .string({ error: TEXT_REQUIRED })
    .min(QUERY_MIN_LENGTH, `Please enter at least ${QUERY_MIN_LENGTH} characters.`)
    .max(QUERY_MAX_LENGTH, `Please keep this under ${QUERY_MAX_LENGTH} characters.`),
);

/** The 2-100 character bound on `python_backend.schemas.EntityName`. */
export const entityName = z.preprocess(
  cleanText,
  z
    .string({ error: TEXT_REQUIRED })
    .min(ENTITY_MIN_LENGTH, `Please enter at least ${ENTITY_MIN_LENGTH} characters.`)
    .max(ENTITY_MAX_LENGTH, `Please keep names under ${ENTITY_MAX_LENGTH} characters.`),
);

/**
 * Backend error codes whose `detail` is written for an end user and can be shown
 * verbatim. Everything else gets this layer's own copy: a 401 means the
 * deployment's shared secret is wrong (not something the user can fix), a 422
 * means validation here and in the backend disagree (a bug - and `cleanText`
 * above exists so the known divergence cannot happen), and 500-class codes are
 * by design opaque.
 *
 * The codes this module's own transport raises are handled in
 * `messageForBackendError` before this set is consulted.
 */
const USER_SAFE_CODES = new Set([
  "sql_guard",
  "sql_generation",
  "sql_execution",
  "upstream_llm",
  "database_unavailable",
]);

const GENERIC_MESSAGE = "The analysis service could not complete that request. Please try again.";

const COLD_START_HINT =
  " The service may be waking up after a quiet spell, which can take about a minute.";

/**
 * Per-client cap on how often the analysis pipeline can be driven.
 *
 * A Server Action is a public POST endpoint, so anyone who loads the deployed
 * site can replay these four straight into a metered LLM. The plan defers real
 * auth (sec-4) and the login at src/app/page.tsx is still simulated, so there is
 * no session to check; this is the cheap gap-closer, not the fix. Limits:
 * the counters live in this instance's memory, so a scaled-out or recently
 * cold-started deployment gives each instance its own allowance, and the client
 * key is only as trustworthy as the platform's own forwarded-for header. Ten
 * requests a minute is far above a human driving a pipeline that takes seconds
 * to answer, and far below a loop worth running.
 */
const RATE_LIMIT_MAX_REQUESTS = 10;
const RATE_LIMIT_WINDOW_MS = 60_000;
/** Bounds the map so an attacker rotating the forwarded-for header cannot grow it without end. */
const RATE_LIMIT_MAX_TRACKED_CLIENTS = 5_000;

const RATE_LIMITED_MESSAGE =
  "Too many requests from this network. Please wait a minute and try again.";

const requestWindows = new Map<string, { count: number; startedAt: number }>();

/** The caller's address as the platform reports it, or a shared bucket when it reports none. */
async function clientKey(): Promise<string> {
  const headerList = await headers();
  // The left-most entry is the original client; the platform's proxy appends its own.
  const forwarded = headerList.get("x-forwarded-for")?.split(",")[0]?.trim();
  return forwarded || headerList.get("x-real-ip")?.trim() || "unknown";
}

function isRateLimited(key: string, now: number): boolean {
  const current = requestWindows.get(key);
  if (current && now - current.startedAt < RATE_LIMIT_WINDOW_MS) {
    current.count += 1;
    return current.count > RATE_LIMIT_MAX_REQUESTS;
  }

  if (requestWindows.size >= RATE_LIMIT_MAX_TRACKED_CLIENTS) {
    for (const [trackedKey, tracked] of requestWindows) {
      if (now - tracked.startedAt >= RATE_LIMIT_WINDOW_MS) {
        requestWindows.delete(trackedKey);
      }
    }
  }

  requestWindows.set(key, { count: 1, startedAt: now });
  return false;
}

/** Map a backend failure onto copy that is safe and useful to show the user. */
function messageForBackendError(error: BackendError): string {
  // Raised by src/lib/backend.ts itself, so the message is already this layer's
  // own copy. A timeout or an unreachable host is usually a sleeping free-tier
  // instance, which is worth saying out loud.
  if (error.code === TIMEOUT_CODE || error.code === UNREACHABLE_CODE) {
    return error.message + COLD_START_HINT;
  }
  if (error.code === INVALID_RESPONSE_CODE || error.code === NOT_CONFIGURED_CODE) {
    return error.message;
  }
  if (USER_SAFE_CODES.has(error.code)) {
    return error.message;
  }
  // The id is already in the backend's response header and its logs, and is the
  // only handle anyone has for correlating a report with a log line.
  return error.requestId ? `${GENERIC_MESSAGE} (reference: ${error.requestId})` : GENERIC_MESSAGE;
}

/** First validation problem, phrased for the person who typed the input. */
function messageForInvalidInput(error: z.ZodError): string {
  return error.issues[0]?.message ?? "That input could not be used.";
}

/**
 * Validate, call the backend, and return the outcome as data.
 *
 * This never throws. A Server Action that throws has its message replaced with
 * an opaque digest in a production build (fe-14), so every failure - invalid
 * input, a backend error envelope, a timeout - comes back as
 * `{ ok: false, message }` and survives the boundary intact.
 *
 * @param schema - Validates the untrusted input. A Server Action is a public
 *   endpoint: its declared parameter type is a convenience for callers, not a
 *   runtime guarantee.
 * @param input - Whatever the caller sent.
 * @param path - Backend route, e.g. "/summary".
 * @param toBody - Builds the request body from the validated input.
 */
export async function requestSummary<TIn>(
  schema: ZodType<TIn>,
  input: unknown,
  path: string,
  toBody: (value: TIn) => Record<string, unknown>,
): Promise<SummaryResult> {
  // Before validation on purpose: a flood of malformed calls costs this process
  // the same work as a flood of valid ones.
  if (isRateLimited(await clientKey(), Date.now())) {
    return { ok: false, message: RATE_LIMITED_MESSAGE };
  }

  const parsed = schema.safeParse(input);
  if (!parsed.success) {
    return { ok: false, message: messageForInvalidInput(parsed.error) };
  }

  try {
    const answer = await postToBackend(path, toBody(parsed.data), answerSchema);
    return {
      ok: true,
      data: {
        summary: answer.summary,
        rowCount: answer.row_count,
        truncated: answer.truncated,
      },
    };
  } catch (error: unknown) {
    if (error instanceof BackendError) {
      return { ok: false, message: messageForBackendError(error) };
    }
    // postToBackend only throws BackendError, so this is a bug in this layer:
    // log it in full and tell the user nothing about it.
    console.error("[action] %s failed unexpectedly:", path, error);
    return { ok: false, message: GENERIC_MESSAGE };
  }
}
