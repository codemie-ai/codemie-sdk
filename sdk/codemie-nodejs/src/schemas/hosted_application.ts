import { z } from "zod";

/** Idempotency-Key of a hosted write: 16 to 128 characters of letters, digits and `._:-`. */
export const idempotencyKeySchema = z.string().regex(/^[A-Za-z0-9._:-]{16,128}$/);

/** Client marker header value: non-empty and free of line breaks. */
export const clientMarkerSchema = z
  .string()
  .min(1)
  .refine((value) => !/[\r\n]/.test(value), { message: "must not contain CR or LF" });

/** At most 3 category ids, as the backend allows. */
const categoryIdsSchema = z.array(z.string()).max(3);

/**
 * Filters of the application catalog; `shared` and `status` apply to the `mine` scope only.
 *
 * The hosted input schemas are strict: an unknown key (a typo, or a filter this SDK version does not know)
 * raises `InvalidRequestError` instead of being dropped.
 */
export const hostedApplicationListParamsSchema = z.object({
  scope: z.string().optional(),
  q: z.string().optional(),
  limit: z.number().int().min(1).max(100).optional(),
  cursor: z.string().optional(),
  sort: z.string().optional(),
  artifact_kind: z.string().optional(),
  version_state: z.string().optional(),
  created_by: z.string().optional(),
  project: z.array(z.string()).optional(),
  category: z.array(z.string()).optional(),
  shared: z.enum(["private", "people", "project"]).optional(),
  status: z.enum(["draft", "published", "unpublished"]).optional(),
}).strict();

/** Body of a new application. */
export const hostedApplicationCreateRequestSchema = z.object({
  name: z.string().min(1),
  description: z.string(),
  project: z.string().min(1),
  shared: z.boolean().optional(),
  categories: categoryIdsSchema.optional(),
}).strict();

/** Metadata changes of an application; only the values given are sent. */
export const hostedApplicationUpdateRequestSchema = z.object({
  name: z.string().min(1).optional(),
  description: z.string().optional(),
  project: z.string().min(1).optional(),
  shared: z.boolean().optional(),
  categories: categoryIdsSchema.optional(),
}).strict();

/** Body of a new version whose artifact is uploaded next. */
export const hostedApplicationVersionStartRequestSchema = z.object({
  filename: z.string().min(1),
  artifact_kind: z.enum(["html", "zip"]),
  byte_size: z.number().int().nonnegative(),
  sha256: z.string().optional(),
  routing_mode: z.enum(["static", "spa_history"]).optional(),
  site_root_hint: z.string().optional(),
  entrypoint_hint: z.string().optional(),
}).strict();

/** Page of the versions of an application. */
export const hostedApplicationVersionListParamsSchema = z.object({
  limit: z.number().int().min(1).optional(),
  cursor: z.string().optional(),
}).strict();
