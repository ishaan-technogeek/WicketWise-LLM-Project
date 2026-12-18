"use server";

import { z } from "zod";

import { queryText, requestSummary, type SummaryResult } from "@/app/actions/shared";

// Module-local, not exported: every export of a "use server" file must be an
// async function, and a schema object is not one (fe-3).
const summaryInput = z.object({ entityName: queryText });

/**
 * Summarise one player or team.
 *
 * Exactly one POST per invocation. The flow this replaces awaited the same
 * request twice per branch and discarded the first result, doubling the slowest
 * pipeline in the app (fe-2), then paid for a third LLM pass to paraphrase
 * prose the backend had already written (fe-1).
 */
export async function generateSummary(input: { entityName: string }): Promise<SummaryResult> {
  return requestSummary(summaryInput, input, "/summary", (value) => ({ query: value.entityName }));
}
