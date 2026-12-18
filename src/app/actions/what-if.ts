"use server";

import { z } from "zod";

import { queryText, requestSummary, type SummaryResult } from "@/app/actions/shared";

const whatIfInput = z.object({ scenario: queryText });

/**
 * Project a hypothetical scenario from real statistics.
 *
 * The scenario is sent as the backend's `query` field; /what-if grounds it in
 * rows it fetches itself, so the frontend contributes no model call of its own.
 */
export async function analyzeWhatIf(input: { scenario: string }): Promise<SummaryResult> {
  return requestSummary(whatIfInput, input, "/what-if", (value) => ({ query: value.scenario }));
}
