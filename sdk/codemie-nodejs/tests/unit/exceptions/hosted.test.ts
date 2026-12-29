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
  OriginalMissingError,
  RequestRejectedError,
  RevisionConflictError,
  RevisionRequiredError,
  ServiceBusyError,
  ServiceUnavailableError,
  UnsupportedArtifactError,
  UploadTooLargeError,
  ValidationTimeoutError,
  VersionNotDownloadableError,
  VersionStateError,
  toHostedError,
} from "../../../src/exceptions/hosted";
import {
  clientMarkerSchema,
  hostedApplicationListParamsSchema,
  idempotencyKeySchema,
} from "../../../src/schemas/hosted_application";
import { hostedFailure } from "../hosted_fixtures";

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
    ["NO_LIVE_VERSION", 404, NoLiveVersionError],
    ["VERSION_NOT_DOWNLOADABLE", 404, VersionNotDownloadableError],
    ["ORIGINAL_MISSING", 503, OriginalMissingError],
    ["VALIDATION_IMMUTABLE", 409, VersionStateError],
    ["UPLOAD_TOO_LARGE", 413, UploadTooLargeError],
    ["CSRF_REJECTED", 403, RequestRejectedError],
    ["UNSUPPORTED_MEDIA_TYPE", 415, RequestRejectedError],
    ["DOWNLOADS_BUSY", 429, ServiceBusyError],
    ["STORAGE_UNAVAILABLE", 503, ServiceUnavailableError],
    ["CONTENT_UNAVAILABLE", 503, ServiceUnavailableError],
  ];

  it.each(table)("maps %s to its class", (code, status, cls) => {
    const err = toHostedError(hostedFailure(code, status));
    expect(err).toBeInstanceOf(cls);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe(code);
    expect(err.message).toBe(`backend says ${code}`);
    expect(err.statusCode).toBe(status);
    expect(err.name).toBe(cls.name);
  });

  it("exposes fields on INVALID_REQUEST", () => {
    const err = toHostedError(hostedFailure("INVALID_REQUEST", 422, { details: { fields: [{ name: "x" }] } }));
    expect(err).toBeInstanceOf(InvalidRequestError);
    expect((err as InvalidRequestError).fields).toEqual([{ name: "x" }]);
  });

  it("maps a 429 with retryAfter to ServiceBusyError", () => {
    const src = new ApiError("busy", 429, undefined, undefined, undefined, undefined, 5);
    const err = toHostedError(src);
    expect(err).toBeInstanceOf(ServiceBusyError);
    expect(err.retryAfter).toBe(5);
  });

  it("maps a 503 with retryAfter to ServiceBusyError", () => {
    const err = toHostedError(new ApiError("busy", 503, undefined, undefined, undefined, undefined, 5));
    expect(err).toBeInstanceOf(ServiceBusyError);
    expect(err.retryAfter).toBe(5);
  });

  it.each([
    ["no header", hostedFailure("SOMETHING", 503)],
    ["a lowercase unparsable header", new ApiError("down", 503, undefined, undefined, undefined, { "retry-after": "soon" }, undefined)],
    ["a bare 503", new ApiError("down", 503)],
  ])("maps a 503 with %s to ServiceUnavailableError, not busy", (_name, src) => {
    const err = toHostedError(src);
    expect(err).toBeInstanceOf(ServiceUnavailableError);
    expect(err).not.toBeInstanceOf(ServiceBusyError);
    expect(err).toBeInstanceOf(HostedAppError);
    expect(err.name).toBe("ServiceUnavailableError");
    expect(err.retryAfter).toBeUndefined();
  });

  it.each(["STORAGE_UNAVAILABLE", "CONTENT_UNAVAILABLE"])(
    "maps a 503 %s to busy only with Retry-After",
    (code) => {
      const busy = toHostedError(hostedFailure(code, 503, { headers: { "retry-after": "5" } }));
      expect(busy).toBeInstanceOf(ServiceBusyError);
      expect(busy.retryAfter).toBe(5);
      const unavailable = toHostedError(hostedFailure(code, 503));
      expect(unavailable).toBeInstanceOf(ServiceUnavailableError);
      expect(unavailable).not.toBeInstanceOf(ServiceBusyError);
      expect(unavailable.code).toBe(code);
    },
  );

  it("maps a missing original to a server failure, not to a not-found", () => {
    const err = toHostedError(hostedFailure("ORIGINAL_MISSING", 503));
    expect(err).toBeInstanceOf(OriginalMissingError);
    expect(err).toBeInstanceOf(HostedAppError);
    expect(err).not.toBeInstanceOf(NotFoundError);
    expect(err).not.toBeInstanceOf(ServiceBusyError);
    expect(err.statusCode).toBe(503);
  });

  it("keeps a 429 without Retry-After busy", () => {
    expect(toHostedError(new ApiError("busy", 429))).toBeInstanceOf(ServiceBusyError);
  });

  it("keeps a dropped connection (500 without headers) outside the new class", () => {
    const err = toHostedError(new ApiError("connect ECONNRESET", 500));
    expect(err).not.toBeInstanceOf(ServiceUnavailableError);
    expect(err.constructor).toBe(HostedAppError);
  });

  it("keeps per-creator limit codes as a plain HostedAppError", () => {
    const err = toHostedError(hostedFailure("UPLOAD_CONCURRENCY_LIMIT", 409));
    expect(err.constructor).toBe(HostedAppError);
    expect(err.code).toBe("UPLOAD_CONCURRENCY_LIMIT");
  });

  it("maps a bare 404 to HostedAppNotFoundError", () => {
    const err = toHostedError(new ApiError("nope", 404));
    expect(err).toBeInstanceOf(HostedAppNotFoundError);
    expect(err).toBeInstanceOf(NotFoundError);
  });

  it("copies the context onto the error", () => {
    const err = toHostedError(hostedFailure("REVISION_CONFLICT", 412), {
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
    expect(new OriginalMissingError("x")).not.toBeInstanceOf(HostedAppNotFoundError);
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

describe("instanceof HostedAppError", () => {
  it("catches the not-found kinds, which keep their NotFoundError ancestry", () => {
    for (const err of [
      new HostedAppNotFoundError("gone"),
      new NotManagerError("not a manager"),
      new VersionNotDownloadableError("no artifact"),
      new NoLiveVersionError("no live version"),
      toHostedError(hostedFailure("NOT_FOUND", 404)),
    ]) {
      expect(err).toBeInstanceOf(HostedAppError);
      expect(err).toBeInstanceOf(NotFoundError);
      expect(err).toBeInstanceOf(ApiError);
    }
  });

  it("leaves the subclass checks as they were", () => {
    expect(new NotManagerError("x")).not.toBeInstanceOf(RevisionConflictError);
    expect(new RevisionConflictError("x")).not.toBeInstanceOf(HostedAppNotFoundError);
    expect(new HostedAppError("x")).not.toBeInstanceOf(RevisionConflictError);
    expect(new RevisionConflictError("x")).toBeInstanceOf(HostedAppError);
    expect(new NotFoundError("Resource", "/x")).not.toBeInstanceOf(HostedAppError);
    expect(new Error("x")).not.toBeInstanceOf(HostedAppError);
  });
});

describe("hosted input schemas", () => {
  it("refuse a key they do not know instead of dropping it", () => {
    const result = hostedApplicationListParamsSchema.safeParse({ statuss: "draft" });

    expect(result.success).toBe(false);
    expect(hostedApplicationListParamsSchema.safeParse({ status: "draft" }).success).toBe(true);
  });
});
