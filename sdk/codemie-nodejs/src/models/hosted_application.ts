/** Models for hosted application operations (`/v1/hosted-applications`). */

import type { Readable } from "node:stream";

/** What the caller may do with hosted applications on this stand. */
export interface HostedApplicationCapabilities {
  create: boolean;
  view: boolean;
  disabled_reason?: string | null;
  launch_policy?: Record<string, unknown> | null;
  limits: Record<string, unknown>;
}

/** Storage quota of the caller, in bytes. */
export interface HostedApplicationUsage {
  byte_limit: number;
  available_bytes: number;
  stored_bytes: number;
  reserved_bytes: number;
}

export interface HostedApplicationCreator {
  id?: string | null;
  username?: string | null;
  name?: string | null;
}

export interface HostedApplicationCategory {
  id: string;
  name: string;
}

/** An application as the caller sees it; the fields after `has_cover` are present for managers only. */
export interface HostedApplication {
  id: string;
  name: string;
  description?: string | null;
  artifact_kind?: string | null;
  updated_at?: string | null;
  publisher?: Record<string, unknown> | null;
  project?: string | null;
  shared: boolean;
  is_global: boolean;
  categories: HostedApplicationCategory[];
  created_by?: HostedApplicationCreator | null;
  /** Lowercase abilities: `read`, `write`, `delete`. */
  user_abilities: string[];
  can_share: boolean;
  can_moderate: boolean;
  suspended: boolean;
  suspension_refuses?: unknown;
  has_active_version: boolean;
  has_cover: boolean;
  selected_version_id?: string | null;
  active_version_id?: string | null;
  lifecycle_state?: string | null;
  revision?: number | null;
  /** Value to send as If-Match on the next change. */
  etag?: string | null;
  created_at?: string | null;
}

export interface HostedApplicationList {
  items: HostedApplication[];
  next_cursor?: string | null;
}

/** A new version whose artifact is yet to be uploaded. */
export interface HostedApplicationVersionStart {
  version_id: string;
  sequence: number;
  upload_id: string;
  generation: number;
  expires_at?: string | null;
  upload_path?: string | null;
  upload_etag: string;
  version_etag: string;
  app_etag: string;
  limits: Record<string, unknown>;
}

/** Receipt of a stored artifact. */
export interface HostedApplicationUploadReceipt {
  upload_id: string;
  generation: number;
  state: string;
  received_bytes: number;
  sha256: string;
  upload_etag: string;
  version_etag: string;
}

/** Answer to completing an upload, configuring or retrying a version: validation is queued. */
export interface HostedApplicationVersionQueued {
  job_id?: string | null;
  state: string;
  version_etag?: string | null;
  upload_etag?: string | null;
}

/** A version of an application with its validation state. */
export interface HostedApplicationVersion {
  id: string;
  sequence: number;
  filename?: string | null;
  artifact_kind?: string | null;
  expected_bytes?: number | null;
  /** uploading, queued, validating, awaiting_configuration, accepted, failed, rejected or canceled. */
  validation_state: string;
  security_state?: string | null;
  can_preview: boolean;
  can_activate: boolean;
  can_download?: boolean;
  revision?: number | null;
  etag?: string | null;
  configuration_revision?: number | null;
  requested_configuration: Record<string, unknown>;
  candidate_manifest_digest?: string | null;
  upload?: { etag?: string; generation?: number } | null;
  created_at?: string | null;
  job?: { details?: { error_code?: string; retry_count?: number } } | null;
  accepted?: Record<string, unknown> | null;
}

export interface HostedApplicationVersionList {
  items: HostedApplicationVersion[];
  next_cursor?: string | null;
}

/** Validation report of a version: detected options, findings and the rejection code. */
export interface HostedApplicationValidationReport {
  state: string;
  job_id?: string | null;
  phase?: string | null;
  candidate_manifest_digest?: string | null;
  roots: string[];
  entries: string[];
  warnings: unknown[];
  errors: Array<Record<string, unknown>>;
  configuration_revision?: number | null;
  file_count: number;
  expanded_bytes: number;
  next_offset?: number | null;
  error_code?: string | null;
  scanner?: unknown;
  policy_version?: string | null;
  etag?: string | null;
}

/** Options of a hosted write. */
export interface HostedWriteOptions {
  /**
   * Revision (the body `etag`) the change is based on. Read from the platform when left out, which gives
   * no lost-update protection.
   */
  if_match?: string;
  /**
   * Caller-chosen Idempotency-Key, to repeat a change safely; generated when absent. The platform ties a
   * key to the If-Match it came with, so a change that reads the revision needs `if_match` with it.
   */
  idempotency_key?: string;
}

/** Answer of `uploadVersion`: the started version's id with the answer to completing its upload. */
export interface HostedApplicationUploadResult extends HostedApplicationVersionQueued {
  version_id: string;
}

/**
 * Where a multi-step upload stopped after start, so the caller can reset, complete or cancel it.
 *
 * The etags and generation are re-read from the version when the step fails (best effort), as the platform
 * moves them when it accepts the transfer, before the bytes arrive.
 */
export interface HostedApplicationUploadHandle {
  /** The step that failed; an error at start carries no handle, as no version exists yet. */
  step: "transfer" | "complete";
  version_id: string;
  upload_id: string;
  generation: number;
  version_etag: string;
  upload_etag: string;
  /** Digest of the artifact, which `completeVersion` needs. */
  sha256: string;
}

/** Outcome of waiting for validation. */
export interface HostedApplicationValidationOutcome {
  version: HostedApplicationVersion;
  report?: HostedApplicationValidationReport;
}

/** A downloaded artifact as a stream. */
export interface HostedApplicationDownload {
  stream: Readable;
  filename: string | null;
  content_type: string;
  content_length?: number;
}

/** Answer to deleting an application: the purge is queued. */
export interface HostedApplicationDeletion {
  state: string;
  job_id?: string | null;
  application?: Record<string, unknown> | null;
}

/** Filters of the application catalog; unset values are not sent. */
export interface HostedApplicationListParams {
  /** mine, project, marketplace or shared. */
  scope?: string;
  /** Search text over name and description. */
  q?: string;
  /** Page size, 1 to 100. */
  limit?: number;
  /** `next_cursor` of the previous page. */
  cursor?: string;
  /** updated_desc, created_desc or name_asc. */
  sort?: string;
  artifact_kind?: string;
  version_state?: string;
  /** Creator display name. */
  created_by?: string;
  /** Project names; each one is sent as its own `project` parameter. */
  project?: string[];
  /** Category ids; each one is sent as its own `category` parameter. */
  category?: string[];
  /** mine scope only: private, people or project. */
  shared?: string;
  /** mine scope only: draft, published or unpublished. */
  status?: string;
}

/** A new application. */
export interface HostedApplicationCreateRequest {
  name: string;
  description: string;
  project: string;
  /** Share with every member of `project`. */
  shared?: boolean;
  /** Up to 3 category ids. */
  categories?: string[];
}

/** Metadata changes of an application; only the values given are sent. */
export interface HostedApplicationUpdateRequest {
  name?: string;
  description?: string;
  project?: string;
  shared?: boolean;
  /** Up to 3 category ids that replace the current ones; an empty list clears them. */
  categories?: string[];
}

/** A new version whose artifact is uploaded next. */
export interface HostedApplicationVersionStartRequest {
  /** Name of the artifact, `.html` or `.zip`. */
  filename: string;
  artifact_kind: "html" | "zip";
  /** Size of the artifact in bytes. */
  byte_size: number;
  /** Hex digest the stored bytes must match, when known. */
  sha256?: string;
  routing_mode?: "static" | "spa_history";
  /** Folder of the site inside a ZIP. */
  site_root_hint?: string;
  /** Entry page inside a ZIP. */
  entrypoint_hint?: string;
}

/** Position of the upload an artifact is sent to, from the started version. */
export interface HostedApplicationArtifactTarget {
  upload_etag: string;
  generation: number;
}

/** Finishes an upload; the values come from the started version and the upload receipt. */
export interface HostedApplicationVersionCompleteRequest {
  upload_id: string;
  sha256: string;
  generation: number;
}

export interface HostedApplicationVersionListParams {
  limit?: number;
  cursor?: string;
}

export interface HostedApplicationValidationParams {
  offset?: number;
  limit?: number;
}

/** Site root and entry page of a version that awaits configuration, from its validation report. */
export interface HostedApplicationVersionConfiguration {
  site_root: string;
  entrypoint_path: string;
  routing_mode: "static" | "spa_history";
  candidate_manifest_digest: string;
  configuration_revision: number;
}

/** The accepted version to make live. */
export interface HostedApplicationActivateRequest {
  version_id: string;
}

/** Restarts an upload; the generation is read from the version when absent. */
export interface HostedApplicationUploadResetRequest {
  generation?: number;
}
