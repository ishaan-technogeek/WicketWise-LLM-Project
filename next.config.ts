import type { NextConfig } from "next";

/**
 * Response headers only.
 *
 * The two escapes this file used to carry switched off type checking and
 * linting during `next build` - the only two checks the project had - and let
 * the errors the audit found accumulate unseen (fe-10, ci-1). With them gone,
 * `npm run build` fails on a type error or a lint error, which is what makes
 * the CI gate real.
 *
 * `images.remotePatterns` is also gone: nothing uses `next/image` (the one
 * remote avatar renders through Radix, i.e. a plain `img`), so the allowlist
 * described a host no image loader ever asks about.
 */

/**
 * Applied to every response. The app renders model-written prose and replays
 * locally stored history into the DOM, and the host adds only HSTS, so without
 * these a sniffed content type or a framed page is nobody's problem.
 *
 * A Content-Security-Policy is deliberately NOT here: next-themes writes the
 * theme class from an inline script before hydration, so a useful CSP needs a
 * per-request nonce and middleware, which is more than a header list can carry.
 * Tracked as follow-up rather than shipped half-done.
 */
const SECURITY_HEADERS = [
  // Stops a response being re-interpreted as a type the server never declared.
  { key: "X-Content-Type-Options", value: "nosniff" },
  // Full URLs stay on same-origin navigations; cross-origin gets the origin only.
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Nothing here is meant to be embedded, and clickjacking a Server Action trigger is cheap.
  { key: "X-Frame-Options", value: "DENY" },
];

const nextConfig: NextConfig = {
  // The framework and its major version are not a secret worth a header.
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: SECURITY_HEADERS }];
  },
};

export default nextConfig;
