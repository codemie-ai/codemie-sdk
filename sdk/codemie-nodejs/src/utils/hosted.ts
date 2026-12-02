/** Helpers shared by the hosted application operations (`/v1/hosted-applications`). */

import { randomUUID } from "node:crypto";
import { InvalidRequestError } from "../exceptions/hosted";
import type { HostedApplication } from "../models/hosted_application";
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

/** Path under the hosted base; every segment is quoted, so an id cannot leave its place. */
export function hostedPath(...segments: string[]): string {
  return [
    HOSTED_BASE,
    ...segments.map((segment) => {
      if (!segment) throw new Error("hosted application path id must not be empty");
      return encodeURIComponent(segment);
    }),
  ].join("/");
}

/** True when the caller manages the application: only managers get its `etag`. */
export function managesApp(app: Pick<HostedApplication, "etag">): boolean {
  return typeof app.etag === "string" && app.etag.length > 0;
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

/** Drops the keys whose value is `undefined`, so the backend only sees the fields given. */
export function definedOnly<T extends object>(value: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(value).filter(([, entry]) => entry !== undefined),
  ) as Partial<T>;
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
