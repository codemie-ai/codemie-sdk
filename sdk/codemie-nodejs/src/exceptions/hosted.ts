import type { AnyJson } from "../models/common";
import type { HostedApplicationUploadHandle } from "../models/hosted_application";
import { ApiError, NotFoundError } from "./exceptions";
import type { ApiErrorRequestContext } from "./exceptions";

/** Options accepted by every hosted error, so one can be built with or without an HTTP response. */
export interface HostedErrorOptions {
  /** Backend error code, e.g. `REVISION_CONFLICT`. */
  code?: string;
  /** The backend `error.details` object. */
  details?: AnyJson;
  statusCode?: number;
  response?: AnyJson;
  body?: unknown;
  request?: ApiErrorRequestContext;
  headers?: Record<string, string>;
  retryAfter?: number;
  /** Idempotency-Key of the failed write. */
  idempotencyKey?: string;
  /** If-Match value of the failed write. */
  ifMatch?: string;
  /** Position of a partial upload, so the caller can continue it. */
  uploadHandle?: HostedApplicationUploadHandle;
  /** The error this one was built from. */
  cause?: unknown;
}

/** Context of the failed request that `toHostedError` copies onto the error. */
export interface HostedErrorContext {
  idempotencyKey?: string;
  ifMatch?: string;
}

type HostedFields = {
  code?: string;
  details?: AnyJson;
  idempotencyKey?: string;
  ifMatch?: string;
  uploadHandle?: HostedApplicationUploadHandle;
};

function applyHostedFields(target: HostedFields & { cause?: unknown }, options: HostedErrorOptions): void {
  target.code = options.code;
  target.details = options.details;
  target.idempotencyKey = options.idempotencyKey;
  target.ifMatch = options.ifMatch;
  target.uploadHandle = options.uploadHandle;
  if (options.cause !== undefined) {
    target.cause = options.cause;
  }
}

/**
 * Base error of the hosted-application operations.
 *
 * `instanceof HostedAppError` matches every hosted error, the not-found kinds included: those extend
 * `NotFoundError` (see `HostedAppNotFoundError`), so a handler for either base catches them.
 */
export class HostedAppError extends ApiError implements HostedFields {
  code?: string;
  details?: AnyJson;
  idempotencyKey?: string;
  ifMatch?: string;
  uploadHandle?: HostedApplicationUploadHandle;

  /** Widens only `instanceof HostedAppError` itself; its subclasses keep the plain prototype check. */
  static [Symbol.hasInstance](value: unknown): boolean {
    // `this` is the class on the right of `instanceof`; the class name here would make every subclass check
    // test HostedAppError's prototype instead of its own.
    // biome-ignore lint/complexity/noThisInStatic: see above
    if (this === HostedAppError && value instanceof HostedAppNotFoundError) return true;
    // biome-ignore lint/complexity/noThisInStatic: see above
    return Function.prototype[Symbol.hasInstance].call(this, value);
  }

  constructor(message: string, options: HostedErrorOptions = {}) {
    super(
      message,
      options.statusCode,
      options.response,
      options.request,
      options.body,
      options.headers,
      options.retryAfter,
    );
    this.name = "HostedAppError";
    applyHostedFields(this, options);
  }
}

/**
 * The application (or a part of it) does not exist or is not visible to the caller.
 *
 * Extends `NotFoundError`, and `instanceof HostedAppError` matches it too.
 */
export class HostedAppNotFoundError extends NotFoundError implements HostedFields {
  code?: string;
  details?: AnyJson;
  idempotencyKey?: string;
  ifMatch?: string;
  uploadHandle?: HostedApplicationUploadHandle;

  constructor(message: string, options: HostedErrorOptions = {}) {
    super("hosted application", "", {
      message,
      response: options.response,
      body: options.body,
      request: options.request,
      headers: options.headers,
      retryAfter: options.retryAfter,
    });
    this.name = "HostedAppNotFoundError";
    applyHostedFields(this, options);
  }
}

export class RevisionConflictError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "RevisionConflictError";
  }
}

export class RevisionRequiredError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "RevisionRequiredError";
  }
}

export class IdempotencyConflictError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "IdempotencyConflictError";
  }
}

/** The request was refused as malformed; `fields` lists the offending fields when the backend gave them. */
export class InvalidRequestError extends HostedAppError {
  /** From `details.fields`; an empty array when the backend sent none. */
  fields: unknown[];

  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "InvalidRequestError";
    const fields = options.details?.fields;
    this.fields = Array.isArray(fields) ? fields : [];
  }
}

export class FeatureDisabledError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "FeatureDisabledError";
  }
}

export class AccountNotSupportedError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "AccountNotSupportedError";
  }
}

export class AuthenticationRequiredError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "AuthenticationRequiredError";
  }
}

export class VersionStateError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "VersionStateError";
  }
}

/** The artifact is over the size limit; also raised locally before any upload. */
export class UploadTooLargeError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "UploadTooLargeError";
  }
}

/** The artifact is not of a supported type; raised locally before any upload. */
export class UnsupportedArtifactError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "UnsupportedArtifactError";
  }
}

export class RequestRejectedError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "RequestRejectedError";
  }
}

/** The service is busy (429, or 503 with `Retry-After`); see `retryAfter`. */
export class ServiceBusyError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "ServiceBusyError";
  }
}

/**
 * The service answered 503 without a usable `Retry-After`; the SDK does not retry it.
 * Not a `ServiceBusyError`: nothing tells when to try again.
 */
export class ServiceUnavailableError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "ServiceUnavailableError";
  }
}

/** Raised locally when waiting for validation ran out of time. */
export class ValidationTimeoutError extends HostedAppError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "ValidationTimeoutError";
  }
}

/** Download: the caller is not a manager of the application. */
export class NotManagerError extends HostedAppNotFoundError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "NotManagerError";
  }
}

/** Download: the version has no downloadable artifact. */
export class VersionNotDownloadableError extends HostedAppNotFoundError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "VersionNotDownloadableError";
  }
}

/** Download: the application has no live version. */
export class NoLiveVersionError extends HostedAppNotFoundError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "NoLiveVersionError";
  }
}

/** Download: the original artifact is missing from storage. */
export class OriginalMissingError extends HostedAppNotFoundError {
  constructor(message: string, options: HostedErrorOptions = {}) {
    super(message, options);
    this.name = "OriginalMissingError";
  }
}

/** Any hosted error: `HostedAppError` or a not-found kind, which extends `NotFoundError` instead. */
export type AnyHostedError = HostedAppError | HostedAppNotFoundError;

type HostedErrorFactory = (message: string, options: HostedErrorOptions) => AnyHostedError;

const CODE_TABLE: Record<string, HostedErrorFactory> = {
  REVISION_CONFLICT: (m, o) => new RevisionConflictError(m, o),
  PRECONDITION_REQUIRED: (m, o) => new RevisionRequiredError(m, o),
  IDEMPOTENCY_CONFLICT: (m, o) => new IdempotencyConflictError(m, o),
  IDEMPOTENCY_EXPIRED: (m, o) => new IdempotencyConflictError(m, o),
  INVALID_REQUEST: (m, o) => new InvalidRequestError(m, o),
  INVALID_IDEMPOTENCY_KEY: (m, o) => new InvalidRequestError(m, o),
  FEATURE_DISABLED: (m, o) => new FeatureDisabledError(m, o),
  ACCOUNT_NOT_SUPPORTED: (m, o) => new AccountNotSupportedError(m, o),
  AUTHENTICATION_REQUIRED: (m, o) => new AuthenticationRequiredError(m, o),
  NOT_FOUND: (m, o) => new HostedAppNotFoundError(m, o),
  NO_LIVE_VERSION: (m, o) => new NoLiveVersionError(m, o),
  VERSION_NOT_DOWNLOADABLE: (m, o) => new VersionNotDownloadableError(m, o),
  ORIGINAL_MISSING: (m, o) => new OriginalMissingError(m, o),
  VALIDATION_IMMUTABLE: (m, o) => new VersionStateError(m, o),
  UPLOAD_TOO_LARGE: (m, o) => new UploadTooLargeError(m, o),
  CSRF_REJECTED: (m, o) => new RequestRejectedError(m, o),
  UNSUPPORTED_MEDIA_TYPE: (m, o) => new RequestRejectedError(m, o),
  STORAGE_UNAVAILABLE: (m, o) => new ServiceBusyError(m, o),
  CONTENT_UNAVAILABLE: (m, o) => new ServiceBusyError(m, o),
};

function isRecord(value: unknown): value is AnyJson {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Turn a generic `ApiError` into the matching hosted error.
 *
 * Order: the backend code, then the status (404 to not-found, 429 and 503 with `Retry-After` to busy, 503 without it to unavailable), then `HostedAppError`.
 */
export function toHostedError(err: ApiError, ctx: HostedErrorContext = {}): AnyHostedError {
  const envelope = isRecord(err.response?.error) ? err.response?.error : undefined;
  const details = isRecord(envelope?.details) ? envelope.details : undefined;
  const code = typeof details?.code === "string" ? details.code : undefined;
  const message = typeof envelope?.message === "string" && envelope.message ? envelope.message : err.message;
  const options: HostedErrorOptions = {
    code,
    details,
    statusCode: err.statusCode,
    response: err.response,
    body: err.body,
    request: err.request,
    headers: err.headers,
    retryAfter: err.retryAfter,
    idempotencyKey: ctx.idempotencyKey,
    ifMatch: ctx.ifMatch,
    cause: err,
  };

  const byCode = code ? CODE_TABLE[code] : undefined;
  if (byCode) {
    return byCode(message, options);
  }
  if (err.statusCode === 404) {
    return new HostedAppNotFoundError(message, options);
  }
  if (err.statusCode === 429 || (err.statusCode === 503 && typeof err.retryAfter === "number" && Number.isFinite(err.retryAfter))) {
    return new ServiceBusyError(message, options);
  }
  if (err.statusCode === 503) {
    return new ServiceUnavailableError(message, options);
  }
  return new HostedAppError(message, options);
}
