"use server";

import { z } from "zod";

import { entityName, requestSummary, type SummaryResult } from "@/app/actions/shared";

const h2hInput = z.object({
  entity1: entityName,
  entity2: entityName,
  // Curated copy like the two text fields: shared.ts shows the first issue's
  // message to the user, so Zod's own "Invalid option: expected one of..." would
  // otherwise be the one string in this layer written for a compiler rather than
  // a person. Only reachable through a tampered or stale call - the Select
  // constrains the UI - which is exactly the case the other fields handle too.
  compareBy: z.enum(["player", "team"], {
    error: "Choose whether you are comparing players or teams.",
  }),
});

/**
 * Compare two players or two teams.
 *
 * The first thing in this repo to reach POST /h2h: the previous flow fetched
 * two independent /summary calls and had an LLM stitch them together, leaving
 * H2HPlanner - which does the real pairwise SQL - unreachable (fe-5, llm-11).
 *
 * The two entities travel as separate fields, so nothing has to split a
 * sentence on " vs " and no name containing those letters can be misread.
 */
export async function analyzeHeadToHead(input: {
  entity1: string;
  entity2: string;
  compareBy: "player" | "team";
}): Promise<SummaryResult> {
  return requestSummary(h2hInput, input, "/h2h", (value) => ({
    entity1: value.entity1,
    entity2: value.entity2,
    compare_by: value.compareBy,
  }));
}
