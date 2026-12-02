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
  /** Revision (the body `etag`) the change is based on. */
  if_match?: string;
  /** Caller-chosen Idempotency-Key; generated when absent. */
  idempotency_key?: string;
}

/** Where a multi-step upload stopped, so the caller can continue it. */
export interface HostedApplicationUploadHandle {
  step: "start" | "transfer" | "complete";
  version_id: string;
  upload_id: string;
  generation: number;
  version_etag: string;
  upload_etag: string;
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
