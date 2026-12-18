/**
 * The length bounds on user-supplied text, shared by the client controls and
 * the server-side Zod schemas so they cannot drift apart.
 *
 * These mirror `QueryText` and `EntityName` in python_backend/schemas.py. The
 * client guards used to allow one non-blank character, so a two-character
 * question made a full round trip only to come back as a validation message the
 * user had already been able to avoid.
 *
 * No directive and no imports: this module is read from both client components
 * and the server action layer.
 */

/** python_backend.schemas.QueryText: min_length=3. */
export const QUERY_MIN_LENGTH = 3;
/** python_backend.schemas.QueryText: max_length=500. */
export const QUERY_MAX_LENGTH = 500;
/** python_backend.schemas.EntityName: min_length=2. */
export const ENTITY_MIN_LENGTH = 2;
/** python_backend.schemas.EntityName: max_length=100. */
export const ENTITY_MAX_LENGTH = 100;
