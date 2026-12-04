import type { AnyJson } from "../models/common";
import type { ContractCoverage, ContractIssue } from "../models/workflow";

/** Useful diagnostic context, excluding request headers, body and query values. */
export interface ApiErrorRequestContext {
  method?: string;
  path?: string;
  requestId?: string;
  code?: string;
}

export class CodeMieError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "CodeMieError";
  }
}

export class ApiError extends CodeMieError {
  statusCode?: number;
  response?: AnyJson;
  /** Raw response body exactly as received; may be a string, array, null or object. */
  body?: unknown;
  request?: ApiErrorRequestContext;
  /** Response headers with lower-cased names; absent when no response was received. */
  headers?: Record<string, string>;
  /** Seconds to wait before retrying, parsed from `Retry-After`; absent when missing or unparseable. */
  retryAfter?: number;

  constructor(
    message: string,
    statusCode?: number,
    response?: AnyJson,
    request?: ApiErrorRequestContext,
    body?: unknown,
    headers?: Record<string, string>,
    retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
    this.statusCode = statusCode;
    this.response = response;
    this.body = body === undefined ? response : body;
    this.request = request;
    this.headers = headers;
    this.retryAfter = retryAfter;
  }
}

export class NotFoundError extends ApiError {
  constructor(
    resourceType: string,
    resourceId: string,
    details?: {
      message?: string;
      response?: AnyJson;
      body?: unknown;
      request?: ApiErrorRequestContext;
      headers?: Record<string, string>;
      retryAfter?: number;
    },
  ) {
    super(
      details?.message || `${resourceType} with ${resourceId} not found`,
      404,
      details?.response,
      details?.request,
      details?.body,
      details?.headers,
      details?.retryAfter,
    );
    this.name = "NotFoundError";
  }
}

/**
 * A workflow save or dry-run was rejected by contract validation (HTTP 400
 * with error.details.error_type "contract_validation"). Issue text comes from
 * the workflow author: escape it before rendering it as HTML.
 */
export class ContractValidationError extends ApiError {
  errors: ContractIssue[];
  warnings: ContractIssue[];
  coverage?: ContractCoverage | null;
  /** Number of warnings omitted by the backend cap; 0 when none */
  warnings_truncated: number;

  constructor(
    message: string,
    details: {
      errors: ContractIssue[];
      warnings?: ContractIssue[];
      coverage?: ContractCoverage | null;
      warnings_truncated?: number;
    },
    source?: ApiError,
  ) {
    super(message, source?.statusCode ?? 400, source?.response, source?.request, source?.body);
    this.name = "ContractValidationError";
    this.errors = details.errors;
    this.warnings = details.warnings ?? [];
    this.coverage = details.coverage ?? null;
    this.warnings_truncated = details.warnings_truncated ?? 0;
  }
}
