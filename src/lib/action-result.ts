/**
 * The server/client contract for every Server Action in src/app/actions/.
 *
 * Deliberately in its own directive-free, import-free module. The type used to
 * be declared in src/hooks/use-ai-feature.ts - a "use client" module that also
 * pulls in the toast store - and was imported from the server action layer. It
 * compiled only because the import was erased by `import type`; dropping that
 * one keyword during a refactor would have pulled a client module into the
 * server graph for a reason no error message would explain. The hook re-exports
 * this type, so existing client imports keep working.
 */
export type ActionResult<T> = { ok: true; data: T } | { ok: false; message: string };
