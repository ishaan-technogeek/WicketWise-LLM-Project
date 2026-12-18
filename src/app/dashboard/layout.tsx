/**
 * Exists for one reason: to pin this segment's function duration above
 * `BACKEND_TIMEOUT_MS` (src/lib/backend.ts).
 *
 * All four Server Actions run inside the /dashboard function, and page.tsx is a
 * "use client" module, where a route segment config export is not allowed - so
 * the 90s backend timeout had nowhere to be reconciled with the platform limit
 * and silently inherited whatever the host defaults to. Below 90s the function
 * is killed before the AbortSignal fires and the user gets an opaque platform
 * error instead of the cold-start copy the timeout exists to produce.
 *
 * 120 is inside Vercel Hobby's 300s ceiling for fluid-compute functions
 * (.team/research-hosting.md) and leaves 30s of headroom over the timeout, so
 * the frontend's own AbortSignal is always the one that fires.
 *
 * A server component with no "use client": it only re-renders its children, so
 * it adds no client bundle.
 */
export const maxDuration = 120;

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
