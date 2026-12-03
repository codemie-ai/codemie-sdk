/** Helpers shared by the hosted application operations (`/v1/hosted-applications`). */

import { randomUUID } from "node:crypto";
import type { z } from "zod";
import { InvalidRequestError } from "../exceptions/hosted";
import type { HostedApplication, HostedWriteOptions } from "../models/hosted_application";
import { clientMarkerSchema, idempotencyKeySchema } from "../schemas/hosted_application";

export const HOSTED_BASE = "/v1/hosted-applications";

export const IDEMPOTENCY_KEY_HEADER = "Idempotency-Key";
export const IF_MATCH_HEADER = "If-Match";
export const CLIENT_MARKER_HEADER = "X-CodeMie-Client";
export const UPLOAD_GENERATION_HEADER = "X-Upload-Generation";

/** Validation failure codes the backend retries by itself; a wait keeps polling while one is within its retry budget. */
export const RETRYABLE_VALIDATION_CODES: ReadonlySet<string> = new Set([
  "VALIDATION_UNAVAILABLE",
  "STORAGE_UNAVAILABLE",
  "STORAGE_LIMIT",
  "STORAGE_IMMUTABLE",
  "WRITER_ACTIVE",
  "UPLOAD_SIZE_MISMATCH",
  "CONTENT_UNAVAILABLE",
  "SERVICE_BUSY",
]);

/**
 * Path under the hosted base; every segment is quoted, so an id cannot leave its place.
 *
 * An empty id, `.` or `..` raises `InvalidRequestError` (code `INVALID_REQUEST`): quoting leaves dots as
 * they are, and the URL parser would resolve such a segment to another route.
 */
export function hostedPath(...segments: string[]): string {
  return [
    HOSTED_BASE,
    ...segments.map((segment) => {
      if (!segment || segment === "." || segment === "..") {
        throw new InvalidRequestError(
          `hosted application path id must not be empty, "." or "..": got ${JSON.stringify(segment)}`,
          { code: "INVALID_REQUEST" },
        );
      }
      return encodeURIComponent(segment);
    }),
  ].join("/");
}

/** True when the caller manages the application: only managers get its `etag`. */
export function managesApp(app: Pick<HostedApplication, "etag">): boolean {
  return typeof app.etag === "string" && app.etag.length > 0;
}

/** True when the caller's abilities on the application include `write`. */
export function canWriteApp(app: Pick<HostedApplication, "user_abilities">): boolean {
  return Array.isArray(app.user_abilities) && app.user_abilities.includes("write");
}

/**
 * Checks caller input against its zod schema and gives the parsed value.
 *
 * A mismatch raises `InvalidRequestError` (code `INVALID_REQUEST`, `fields` naming the offending keys)
 * before anything is sent.
 */
export function parseHostedInput<T>(schema: z.ZodType<T>, value: unknown, what: string): T {
  const result = schema.safeParse(value);
  if (result.success) return result.data;
  const issues = result.error.issues.map((issue) => ({
    field: issue.path.map(String).join(".") || "(root)",
    message: issue.message,
  }));
  throw new InvalidRequestError(
    `Invalid ${what}: ${issues.map((issue) => `${issue.field}: ${issue.message}`).join("; ")}`,
    { code: "INVALID_REQUEST", details: { fields: issues.map((issue) => issue.field) } },
  );
}

/**
 * The Idempotency-Key of a write: the caller's key once it passes the key rule, or a fresh UUID.
 *
 * A malformed key raises `InvalidRequestError` (code `INVALID_IDEMPOTENCY_KEY`) before anything is sent.
 */
export function resolveIdempotencyKey(key?: string): string {
  if (key === undefined) return randomUUID();
  if (!idempotencyKeySchema.safeParse(key).success) {
    throw new InvalidRequestError(
      "Idempotency-Key must be 16 to 128 characters of letters, digits and ._:-",
      { code: "INVALID_IDEMPOTENCY_KEY" },
    );
  }
  return key;
}

/** Checks a client marker; it is sent as a header, so it must be one non-empty line. */
export function validateClientMarker(marker?: string): string | undefined {
  if (marker === undefined) return undefined;
  if (!clientMarkerSchema.safeParse(marker).success) {
    throw new Error("clientMarker must be a non-empty string without CR or LF");
  }
  return marker;
}

/**
 * Refuses a caller's Idempotency-Key without an If-Match on a change that reads the revision.
 *
 * The platform ties a key to the If-Match it came with: a repeat that reads the revision again sends a newer
 * one and is refused as `IDEMPOTENCY_CONFLICT`, so such a key would not make a retry safe. Raises
 * `InvalidRequestError` (code `INVALID_REQUEST`) before anything is sent.
 */
export function requireIfMatchWithKey(options: HostedWriteOptions | undefined): void {
  if (options?.idempotency_key !== undefined && options.if_match === undefined) {
    throw new InvalidRequestError(
      "idempotency_key needs if_match: the platform ties a key to its If-Match, so a repeat that " +
        "reads the revision again would be refused as a different change",
      { code: "INVALID_REQUEST" },
    );
  }
}

/** Value of one `name=value` parameter of a Content-Disposition header, unquoted; `undefined` when absent. */
function dispositionParam(header: string, name: string): string | undefined {
  const pattern = new RegExp(`(?:^|[;\\s])${name}\\s*=\\s*("(?:[^"\\\\]|\\\\.)*"|[^;]*)`, "i");
  const raw = pattern.exec(header)?.[1]?.trim();
  if (raw === undefined) return undefined;
  if (raw.startsWith('"') && raw.endsWith('"') && raw.length >= 2) {
    return raw.slice(1, -1).replace(/\\"/g, '"');
  }
  return raw;
}

/**
 * The file name a Content-Disposition header proposes, reduced to a base name; `null` when there is none.
 *
 * `filename*` (percent-decoded, charset and language prefix dropped) wins over `filename`; a malformed
 * escape falls back to `filename`. Path parts split on `/` and `\`, and `''`, `.` or `..` give `null`.
 * Never throws.
 */
export function parseContentDisposition(header?: string): string | null {
  if (!header) return null;
  let candidate: string | undefined;
  const extended = dispositionParam(header, "filename\\*");
  if (extended !== undefined) {
    const quote = extended.indexOf("'");
    const encoded = quote >= 0 ? extended.slice(extended.indexOf("'", quote + 1) + 1) : extended;
    try {
      candidate = decodeURIComponent(encoded);
    } catch {
      candidate = undefined;
    }
  }
  candidate ??= dispositionParam(header, "filename");
  if (candidate === undefined) return null;
  const base = (candidate.split(/[/\\]/).pop() ?? "").trim();
  return base === "" || base === "." || base === ".." ? null : base;
}
