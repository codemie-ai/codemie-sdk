import { describe, expect, it } from "@jest/globals";
import { ApiError, NotFoundError } from "../../../src/exceptions/exceptions";
import {
  AccountNotSupportedError,
  AuthenticationRequiredError,
  FeatureDisabledError,
  HostedAppError,
  HostedAppNotFoundError,
  IdempotencyConflictError,
  InvalidRequestError,
  NoLiveVersionError,
  NotManagerError,
  RequestRejectedError,
  RevisionConflictError,
  RevisionRequiredError,
  ServiceBusyError,
  UnsupportedArtifactError,
  UploadTooLargeError,
  ValidationTimeoutError,
  VersionNotDownloadableError,
  VersionStateError,
  toHostedError,
} from "../../../src/exceptions/hosted";
import { clientMarkerSchema, idempotencyKeySchema } from "../../../src/schemas/hosted_application";

function envelope(code: string, status: number, extra: Record<string, unknown> = {}): ApiError {
  const response = { error: { message: `msg ${code}`, details: { code, ...extra } } };
  return new ApiError("raw", status, response);
}

describe("toHostedError", () => {
  const table: Array<[string, number, new (...a: never[]) => HostedAppError]> = [
    ["REVISION_CONFLICT", 412, RevisionConflictError],
    ["PRECONDITION_REQUIRED", 428, RevisionRequiredError],
    ["IDEMPOTENCY_CONFLICT", 409, IdempotencyConflictError],
    ["IDEMPOTENCY_EXPIRED", 409, IdempotencyConflictError],
    ["INVALID_REQUEST", 422, InvalidRequestError],
    ["INVALID_IDEMPOTENCY_KEY", 422, InvalidRequestError],
    ["FEATURE_DISABLED", 403, FeatureDisabledError],
    ["ACCOUNT_NOT_SUPPORTED", 403, AccountNotSupportedError],
    ["AUTHENTICATION_REQUIRED", 401, AuthenticationRequiredError],
    ["NOT_FOUND", 404, HostedAppNotFoundError],
    ["VALIDATION_IMMUTABLE", 409, VersionStateError],
    ["UPLOAD_TOO_LARGE", 413, UploadTooLargeError],
    ["CSRF_REJECTED", 403, RequestRejectedError],
    ["UNSUPPORTED_MEDIA_TYPE", 415, RequestRejectedError],
    ["DOWNLOADS_BUSY", 429, ServiceBusyError],
    ["STORAGE_UNAVAILABLE", 503, ServiceBusyError],
    ["CONTENT_UNAVAILABLE", 503, ServiceBusyError],
  ];

  it.each(table)("maps %s to its class", (code, status, cls) => {
    const err = toHostedError(envelope(code, status));
    expect(err).toBeInstanceOf(cls);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe(code);
    expect(err.message).toBe(`msg ${code}`);
    expect(err.statusCode).toBe(status);
  });

  it("exposes fields on INVALID_REQUEST", () => {
    const err = toHostedError(envelope("INVALID_REQUEST", 422, { fields: [{ name: "x" }] }));
    expect(err).toBeInstanceOf(InvalidRequestError);
    expect((err as InvalidRequestError).fields).toEqual([{ name: "x" }]);
  });

  it("maps a 429 with retryAfter to ServiceBusyError", () => {
    const src = new ApiError("busy", 429, undefined, undefined, undefined, undefined, 5);
    const err = toHostedError(src);
    expect(err).toBeInstanceOf(ServiceBusyError);
    expect(err.retryAfter).toBe(5);
  });

  it("keeps per-creator limit codes as a plain HostedAppError", () => {
    const err = toHostedError(envelope("UPLOAD_CONCURRENCY_LIMIT", 409));
    expect(err.constructor).toBe(HostedAppError);
    expect(err.code).toBe("UPLOAD_CONCURRENCY_LIMIT");
  });

  it("maps a bare 404 to HostedAppNotFoundError", () => {
    const err = toHostedError(new ApiError("nope", 404));
    expect(err).toBeInstanceOf(HostedAppNotFoundError);
    expect(err).toBeInstanceOf(NotFoundError);
  });

  it("copies the context onto the error", () => {
    const err = toHostedError(envelope("REVISION_CONFLICT", 412), {
      idempotencyKey: "k".repeat(16),
      ifMatch: '"abc"',
    });
    expect(err.idempotencyKey).toBe("k".repeat(16));
    expect(err.ifMatch).toBe('"abc"');
  });

  it("builds local errors without a source", () => {
    expect(new UnsupportedArtifactError("bad type").statusCode).toBeUndefined();
    expect(new ValidationTimeoutError("slow")).toBeInstanceOf(HostedAppError);
    expect(new NotManagerError("x")).toBeInstanceOf(NotFoundError);
    expect(new VersionNotDownloadableError("x")).toBeInstanceOf(HostedAppNotFoundError);
    expect(new NoLiveVersionError("x")).toBeInstanceOf(HostedAppNotFoundError);
    expect(new HostedAppError("m", { code: "LIMITS_UNAVAILABLE" }).code).toBe("LIMITS_UNAVAILABLE");
  });
});

describe("hosted schemas", () => {
  it("validates idempotency keys", () => {
    expect(idempotencyKeySchema.safeParse("a".repeat(16)).success).toBe(true);
    expect(idempotencyKeySchema.safeParse("a".repeat(15)).success).toBe(false);
    expect(idempotencyKeySchema.safeParse("a".repeat(129)).success).toBe(false);
    expect(idempotencyKeySchema.safeParse(`${"a".repeat(16)} b`).success).toBe(false);
  });

  it("validates client markers", () => {
    expect(clientMarkerSchema.safeParse("sdk/1.0").success).toBe(true);
    expect(clientMarkerSchema.safeParse("").success).toBe(false);
    expect(clientMarkerSchema.safeParse("a\r\nb").success).toBe(false);
  });
});
