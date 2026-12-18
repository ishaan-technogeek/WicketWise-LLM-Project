// Importing this module from a client component is a build error, which is the
// point: it is the only place the backend origin and the shared secret are
// read, and neither may ever reach the browser bundle (fe-7, fe-18).
import "server-only";

import { z, type ZodType } from "zod";

// BACKEND_URL has no default. The plan's interface sketch carried a loopback
// fallback, but WP7's first acceptance criterion requires that no loopback
// backend address appear anywhere under src/, and the criterion is the gate -
// so the variable is simply required. Nothing is baked in: .env.example already
// tells a developer which origin to set for local work, and an unset variable
// now produces one unmistakable log line instead of a silent connection refused
// to a port nothing is listening on. The build still succeeds with it unset,
// because it is read per request (see `backendOrigin`).

/**
 * Generous on purpose. The backend deploys to a free tier that sleeps after 15
 * idle minutes and takes about a minute to wake, and the first request after a
 * wake also builds the few-shot index. A tight timeout would turn every
 * cold start into a failure.
 *
 * The hosting platform's own function duration limit has to stay above this, or
 * the function is killed before the AbortSignal fires and the user sees a
 * platform error instead of the copy below. That is pinned in code, not left to
 * a default: src/app/dashboard/layout.tsx exports `maxDuration = 120` for the
 * segment all four actions run in.
 */
export const BACKEND_TIMEOUT_MS = 90_000;

/** Mirrors `python_backend.schemas.AnswerResponse`, the body all four analysis routes return. */
export const answerSchema = z.object({
  summary: z.string(),
  row_count: z.number(),
  truncated: z.boolean(),
});

export type AnswerPayload = z.infer<typeof answerSchema>;

/**
 * Mirrors `python_backend.schemas.ErrorResponse`. `detail` is written by the
 * backend to be client-safe - it never carries generated SQL, SQLite text or
 * credentials - but this layer still decides per code whether to show it
 * (see `messageForBackendError` in src/app/actions/shared.ts).
 */
const errorEnvelopeSchema = z.object({
  detail: z.string(),
  code: z.string(),
  request_id: z.string().optional(),
});

/** The request never left this process: no response, no status, no envelope. */
export const TIMEOUT_CODE = "timeout";
/** DNS failure, connection refused, TLS failure - the backend was not reachable. */
export const UNREACHABLE_CODE = "unreachable";
/** 2xx whose body did not match the expected schema. */
export const INVALID_RESPONSE_CODE = "invalid_response";
/** BACKEND_URL is not set in this environment. */
export const NOT_CONFIGURED_CODE = "not_configured";

/** Status used for failures that produced no HTTP response at all. */
const NO_RESPONSE_STATUS = 0;

/**
 * A failure from, or on the way to, the Python backend.
 *
 * `message` is already client-safe, but the action layer still maps it: a
 * misconfigured shared secret, for instance, must not be reported to the user
 * as an authentication problem they can act on.
 */
export class BackendError extends Error {
  readonly code: string;
  readonly status: number;
  /** The backend's correlation id, when it answered. Also its `X-Request-ID` header. */
  readonly requestId: string | null;

  constructor(message: string, code: string, status: number, requestId: string | null = null) {
    super(message);
    this.name = "BackendError";
    this.code = code;
    this.status = status;
    this.requestId = requestId;
  }
}

/**
 * Resolved per request, never at module load. `next build` must succeed with
 * BACKEND_URL unset, and a module-level read would also freeze the build-time
 * value into a long-lived server module.
 *
 * @throws BackendError - with {@link NOT_CONFIGURED_CODE} when the variable is
 *   missing or blank.
 */
function backendOrigin(): string {
  const configured = process.env.BACKEND_URL?.trim();
  if (!configured) {
    console.error(
      "[backend] BACKEND_URL is not set. Set it to the backend's origin (see .env.example); it must not be prefixed NEXT_PUBLIC_.",
    );
    throw new BackendError(
      "The analysis service is not configured.",
      NOT_CONFIGURED_CODE,
      NO_RESPONSE_STATUS,
    );
  }
  // A trailing slash would produce "//summary", which FastAPI answers with a 404.
  return configured.replace(/\/+$/, "");
}

/** `AbortSignal.timeout` rejects with a "TimeoutError"; a plain abort uses "AbortError". */
function isTimeout(error: unknown): boolean {
  return error instanceof Error && (error.name === "TimeoutError" || error.name === "AbortError");
}

/**
 * Turn a non-2xx response into a `BackendError`, preferring the backend's own
 * error envelope. Reading the body is best-effort: a proxy or the platform
 * itself can answer with HTML, and that must not mask the status code.
 */
async function errorFromResponse(response: Response, path: string): Promise<BackendError> {
  const headerRequestId = response.headers.get("x-request-id");
  let body: unknown = null;
  try {
    body = JSON.parse(await response.text());
  } catch {
    // Not JSON: fall through to the status-only error below.
  }

  const envelope = errorEnvelopeSchema.safeParse(body);
  if (envelope.success) {
    return new BackendError(
      envelope.data.detail,
      envelope.data.code,
      response.status,
      envelope.data.request_id ?? headerRequestId,
    );
  }

  return new BackendError(
    `The analysis service answered ${response.status} for ${path}.`,
    `http_${response.status}`,
    response.status,
    headerRequestId,
  );
}

/**
 * POST JSON to the Python backend and validate the response body.
 *
 * The only network boundary in the frontend. It reads BACKEND_URL and the
 * optional BACKEND_SHARED_SECRET at call time, bounds the request with an
 * `AbortSignal`, checks `response.ok` before touching the body, and parses the
 * body with `schema` - so a non-2xx can no longer be handed to the UI as if it
 * were an answer (fe-6).
 *
 * @throws BackendError - always, and only, this type.
 */
export async function postToBackend<T>(
  path: string,
  body: unknown,
  schema: ZodType<T>,
): Promise<T> {
  // Outside the try below on purpose: a missing BACKEND_URL must surface as
  // "not configured", not be swallowed by the transport classifier.
  const url = `${backendOrigin()}${path}`;

  const headers: Record<string, string> = { "content-type": "application/json" };
  const secret = process.env.BACKEND_SHARED_SECRET?.trim();
  if (secret) {
    headers["x-api-key"] = secret;
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    });
  } catch (error: unknown) {
    // The cause can name the host and port, so it is logged, never thrown onward.
    console.error("[backend] %s did not complete:", path, error);
    throw isTimeout(error)
      ? new BackendError(
          `The analysis service did not answer within ${Math.round(BACKEND_TIMEOUT_MS / 1000)}s.`,
          TIMEOUT_CODE,
          NO_RESPONSE_STATUS,
        )
      : new BackendError(
          "The analysis service could not be reached.",
          UNREACHABLE_CODE,
          NO_RESPONSE_STATUS,
        );
  }

  if (!response.ok) {
    const error = await errorFromResponse(response, path);
    console.error(
      "[backend] %s failed status=%d code=%s request_id=%s",
      path,
      error.status,
      error.code,
      error.requestId ?? "-",
    );
    throw error;
  }

  const parsed = schema.safeParse(await response.json().catch(() => null));
  if (!parsed.success) {
    console.error("[backend] %s returned an unexpected body:", path, parsed.error.issues);
    throw new BackendError(
      "The analysis service returned an unexpected response.",
      INVALID_RESPONSE_CODE,
      response.status,
      response.headers.get("x-request-id"),
    );
  }

  return parsed.data;
}
