"use server";

import { z } from "zod";

import { queryText, requestSummary, type SummaryResult } from "@/app/actions/shared";

const queryInput = z.object({ query: queryText });

/**
 * Answer a free-form question about the dataset.
 *
 * Replaces a Genkit flow that wrapped a single `fetch` in `defineTool` and
 * `defineFlow` with no model involvement at all, and whose flow object was
 * exported from a "use server" file - an SWC error `ignoreBuildErrors` cannot
 * suppress (fe-3).
 */
export async function answerQuery(input: { query: string }): Promise<SummaryResult> {
  return requestSummary(queryInput, input, "/query", (value) => ({ query: value.query }));
}
