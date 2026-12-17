import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Narrow an unknown thrown value to a human-readable message.
 * `catch (e: unknown)` plus this helper replaces every `catch (e: any)` (fe-22),
 * which `@typescript-eslint/no-explicit-any` now rejects outright.
 */
export function getErrorMessage(e: unknown): string {
  if (e instanceof Error && e.message) {
    return e.message;
  }
  if (typeof e === "string" && e) {
    return e;
  }
  return "Something went wrong. Please try again.";
}
