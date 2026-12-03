/** Errors the transport raises for the hosted application tests, built in one place. */

import { ApiError, NotFoundError } from "../../src/exceptions/exceptions";

/**
 * A refusal in the backend's envelope, `{ error: { message, details: { code, ...details } } }`, as the
 * transport raises it. An answer always has headers; `retry-after` among them also sets `retryAfter`.
 */
export function hostedFailure(
  code: string,
  status: number,
  options: { headers?: Record<string, string>; details?: Record<string, unknown> } = {},
): ApiError {
  const { headers = {}, details = {} } = options;
  return new ApiError(
    `raw ${code}`,
    status,
    { error: { message: `backend says ${code}`, details: { code, ...details } } },
    undefined,
    undefined,
    headers,
    headers["retry-after"] ? Number(headers["retry-after"]) : undefined,
  );
}

/** The transport's 404 for `path`, in the backend's envelope with code `NOT_FOUND`. */
export function hostedNotFound(path: string, message = "Not found"): NotFoundError {
  return new NotFoundError("Resource", path, {
    message,
    response: { error: { message, details: { code: "NOT_FOUND" } } },
  });
}

/** No answer at all: the transport reports a dropped connection or a timeout as 500 without headers. */
export function noAnswer(code = "ECONNRESET"): ApiError {
  return new ApiError(`connect ${code}`, 500, undefined, { method: "GET", code });
}
