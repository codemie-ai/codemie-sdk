import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { basename, extname } from "node:path";
import { PassThrough, type Readable } from "node:stream";
import { ApiError } from "../exceptions/exceptions";
import {
  type AnyHostedError,
  HostedAppError,
  HostedAppNotFoundError,
  InvalidRequestError,
  NoLiveVersionError,
  NotManagerError,
  ServiceBusyError,
  UnsupportedArtifactError,
  VersionNotDownloadableError,
  UploadTooLargeError,
  ValidationTimeoutError,
  toHostedError,
} from "../exceptions/hosted";
import type { AuthConfig } from "../models/common";
import type {
  HostedApplication,
  HostedApplicationActivateRequest,
  HostedApplicationArtifactTarget,
  HostedApplicationCapabilities,
  HostedApplicationCreateRequest,
  HostedApplicationDeletion,
  HostedApplicationDownload,
  HostedApplicationList,
  HostedApplicationListParams,
  HostedApplicationUpdateRequest,
  HostedApplicationUploadHandle,
  HostedApplicationUploadReceipt,
  HostedApplicationUploadResetRequest,
  HostedApplicationUploadResult,
  HostedApplicationValidationOutcome,
  HostedApplicationValidationParams,
  HostedApplicationValidationReport,
  HostedApplicationVersion,
  HostedApplicationVersionCompleteRequest,
  HostedApplicationVersionConfiguration,
  HostedApplicationVersionList,
  HostedApplicationVersionListParams,
  HostedApplicationVersionQueued,
  HostedApplicationVersionStart,
  HostedApplicationVersionStartRequest,
  HostedWriteOptions,
} from "../models/hosted_application";
import {
  hostedApplicationCreateRequestSchema,
  hostedApplicationListParamsSchema,
  hostedApplicationUpdateRequestSchema,
  hostedApplicationVersionListParamsSchema,
  hostedApplicationVersionStartRequestSchema,
} from "../schemas/hosted_application";
import {
  CLIENT_MARKER_HEADER,
  HOSTED_BASE,
  IDEMPOTENCY_KEY_HEADER,
  IF_MATCH_HEADER,
  RETRYABLE_VALIDATION_CODES,
  UPLOAD_GENERATION_HEADER,
  canWriteApp,
  hostedPath,
  managesApp,
  parseContentDisposition,
  parseHostedInput,
  requireIfMatchWithKey,
  resolveIdempotencyKey,
  validateClientMarker,
} from "../utils/hosted";
import { omitUndefined } from "../utils/helpers";
import { ApiRequestHandler } from "../utils/http";

/** Options of the hosted service that the shared transport does not carry. */
export interface HostedApplicationServiceOptions {
  /** Sent as `X-CodeMie-Client` on every write; one non-empty line. */
  clientMarker?: string;
}

type HostedMethod = "get" | "post" | "put" | "patch" | "delete";

/** What `send()` puts on the wire besides the headers. */
interface HostedCall {
  path: string;
  params?: Record<string, unknown>;
  data?: unknown;
  /** Extra transport config, e.g. `paramsSerializer` or body size limits. */
  config?: Record<string, unknown>;
}

/**
 * How a write is guarded; a GET takes none.
 *
 * `json`: Idempotency-Key, `Content-Type: application/json` and the If-Match of the caller, or the one
 * `revision` reads when the caller gave none (a write without `revision` sends no If-Match).
 * `artifact`: the artifact PUT, with `application/octet-stream`, the upload If-Match and generation, no key.
 */
type HostedWrite =
  | {
      kind: "json";
      options?: HostedWriteOptions;
      revision?: () => Promise<string | null | undefined>;
    }
  | { kind: "artifact"; ifMatch: string; generation: number };

/** No axios cap on an artifact body; the backend enforces the size limits. */
const UNCAPPED_BODY = {
  maxBodyLength: Number.POSITIVE_INFINITY,
  maxContentLength: Number.POSITIVE_INFINITY,
};

/** Request of `uploadVersion`: the artifact and the options of its version. */
export interface HostedApplicationUploadRequest {
  /** Path of the file, or its bytes (then `filename` is required). */
  source: string | Buffer;
  /** Name of the artifact, `.html`, `.htm` or `.zip`; defaults to the base name of a path. */
  filename?: string;
  /** Defaults to `static`. */
  routing_mode?: "static" | "spa_history";
  site_root_hint?: string;
  entrypoint_hint?: string;
}

/** Options of `waitForValidation`, in seconds. */
export interface HostedApplicationWaitOptions {
  /** Longest total wait; default 1200. */
  timeout?: number;
  /** Pause between polls; default 5. */
  interval?: number;
}

const POLL_REQUEST_CAP_MS = 30_000;
const MAX_VALIDATION_RETRIES = 3;

function artifactKindOf(filename: string): "html" | "zip" {
  const extension = extname(filename).toLowerCase();
  if (extension === ".html" || extension === ".htm") return "html";
  if (extension === ".zip") return "zip";
  throw new UnsupportedArtifactError(
    `Unsupported artifact "${filename}": only .html, .htm and .zip files can be hosted`,
  );
}

const sleep = (ms: number): Promise<void> =>
  new Promise((resolve) => {
    setTimeout(resolve, ms);
  });

/**
 * Hosted static applications: catalog, metadata and the steps of a new version.
 *
 * Every write carries an Idempotency-Key: pass `idempotency_key` to repeat a request safely, or a fresh
 * key is generated per call. Changes to an existing application or version carry its `etag` as If-Match:
 * pass `if_match`, or the service reads the current one first, which gives no lost-update protection. The
 * platform ties a key to the If-Match it came with, so on those changes `idempotency_key` needs `if_match`
 * (otherwise `InvalidRequestError`, nothing sent). A failed write exposes the key and the If-Match it sent,
 * so it can be retried with the same values.
 */
export class HostedApplicationService {
  private api: ApiRequestHandler;
  private clientMarker?: string;

  constructor(config: AuthConfig, options: HostedApplicationServiceOptions = {}) {
    this.clientMarker = validateClientMarker(options.clientMarker);
    this.api = new ApiRequestHandler(config);
  }

  /** What the caller may do; accounts that cannot use the feature get `view: false`. */
  async capabilities(): Promise<HostedApplicationCapabilities> {
    return this.send("get", { path: hostedPath("capabilities") });
  }

  /**
   * List the applications the caller may open; unset filters are not sent.
   *
   * A filter of the wrong shape (e.g. `limit` outside 1 to 100, an unknown `shared` or `status`) raises
   * `InvalidRequestError` before the request.
   */
  async listApplications(params: HostedApplicationListParams = {}): Promise<HostedApplicationList> {
    const filters = parseHostedInput(hostedApplicationListParamsSchema, params, "list parameters");
    return this.send("get", {
      path: HOSTED_BASE,
      params: omitUndefined(filters),
      // `project` and `category` repeat as `project=a&project=b`.
      config: { paramsSerializer: { indexes: null } },
    });
  }

  async getApplication(appId: string): Promise<HostedApplication> {
    return this.send("get", { path: hostedPath(appId) });
  }

  /** Create a private application, or one shared with every member of `project`. */
  async createApplication(
    request: HostedApplicationCreateRequest,
    options: Pick<HostedWriteOptions, "idempotency_key"> = {},
  ): Promise<HostedApplication> {
    const body = parseHostedInput(hostedApplicationCreateRequestSchema, request, "application");
    return this.send(
      "post",
      { path: HOSTED_BASE, data: omitUndefined(body) },
      { kind: "json", options: { idempotency_key: options.idempotency_key } },
    );
  }

  /** Change the metadata of an application; only the values given are sent. */
  async updateApplication(
    appId: string,
    changes: HostedApplicationUpdateRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplication> {
    const body = parseHostedInput(hostedApplicationUpdateRequestSchema, changes, "application changes");
    return this.send(
      "patch",
      { path: hostedPath(appId), data: omitUndefined(body) },
      { kind: "json", options, revision: this.appRevision(appId) },
    );
  }

  /** Delete an application; its files are purged afterwards. */
  async deleteApplication(
    appId: string,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationDeletion> {
    return this.send(
      "delete",
      { path: hostedPath(appId) },
      { kind: "json", options, revision: this.appRevision(appId) },
    );
  }

  /**
   * Start a new version; upload its artifact next with `uploadArtifact`.
   *
   * The capabilities are read first, and a file the account cannot host is refused locally with
   * `UnsupportedArtifactError` (type) or `UploadTooLargeError` (size) before the start is sent. When the
   * account may not create (`create: false`), the check is skipped and the start's own refusal
   * (`FeatureDisabledError`, `AccountNotSupportedError`, `AuthenticationRequiredError`) is raised. Empty
   * limits skip the size check; limits without the size of the type raise `HostedAppError` with code
   * `LIMITS_UNAVAILABLE`.
   *
   * A size or type refusal by the server at start stays `InvalidRequestError`. The per-creator limit codes
   * `UPLOAD_CONCURRENCY_LIMIT`, `VALIDATION_CONCURRENCY_LIMIT`, `QUOTA_EXCEEDED`, `VERSION_LIMIT` and
   * `UPLOAD_EXPIRED` surface as plain `HostedAppError` with `.code`. A started version that is abandoned
   * holds one of the creator's upload slots until it is canceled or swept after 24 hours, so complete,
   * reset or cancel it.
   */
  async startVersion(
    appId: string,
    request: HostedApplicationVersionStartRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionStart> {
    // The key, its If-Match and the body are checked first, so malformed ones send nothing, not even the
    // capabilities read.
    resolveIdempotencyKey(options.idempotency_key);
    requireIfMatchWithKey(options);
    const body = parseHostedInput(hostedApplicationVersionStartRequestSchema, request, "version start");
    await this.checkUploadAllowed(body);
    return this.send(
      "post",
      { path: hostedPath(appId, "versions"), data: omitUndefined(body) },
      { kind: "json", options, revision: this.appRevision(appId) },
    );
  }

  /**
   * Start, transfer and complete a version in one call; the version is then queued for validation.
   *
   * The start carries `options.idempotency_key` when given (with `options.if_match`, which it needs), so a
   * retry after a lost start answer replays that start instead of starting a second version; otherwise it
   * gets a fresh key. Complete carries a fresh key and the transfer none. A file path is read twice as a
   * stream, once for its sha256 and once for the transfer. Local refusals and the server's refusals at
   * start are those of `startVersion`. The answer is complete's, with the `version_id` of the started
   * version.
   *
   * An error after start carries `uploadHandle`: the step reached, the version's latest etags and
   * generation (re-read when the step fails, best effort) and the sha256, so the caller can reset, complete
   * or cancel the version; nothing is canceled automatically. Repeating the whole upload with the same key
   * does not continue it: the replayed start answers with the start's etags, which the transfer has moved.
   */
  async uploadVersion(
    appId: string,
    request: HostedApplicationUploadRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationUploadResult> {
    requireIfMatchWithKey(options);
    const { source } = request;
    let filename: string;
    if (typeof source === "string") {
      filename = request.filename ?? basename(source);
    } else if (request.filename) {
      filename = request.filename;
    } else {
      throw new InvalidRequestError("filename is required when the source is a Buffer", {
        code: "INVALID_REQUEST",
      });
    }
    // Checked before the file is read, and sent as the version's artifact kind.
    const kind = artifactKindOf(filename);
    let byteSize: number;
    let sha256: string;
    let openBody: () => Buffer | Readable;
    if (typeof source === "string") {
      byteSize = (await stat(source)).size;
      const hash = createHash("sha256");
      for await (const chunk of createReadStream(source)) hash.update(chunk as Buffer);
      sha256 = hash.digest("hex");
      openBody = () => createReadStream(source);
    } else {
      byteSize = source.length;
      sha256 = createHash("sha256").update(source).digest("hex");
      openBody = () => source;
    }

    const started = await this.startVersion(
      appId,
      {
        filename,
        artifact_kind: kind,
        byte_size: byteSize,
        sha256,
        routing_mode: request.routing_mode ?? "static",
        site_root_hint: request.site_root_hint,
        entrypoint_hint: request.entrypoint_hint,
      },
      { if_match: options.if_match, idempotency_key: options.idempotency_key },
    );
    const handle: HostedApplicationUploadHandle = {
      step: "transfer",
      version_id: started.version_id,
      upload_id: started.upload_id,
      generation: started.generation,
      version_etag: started.version_etag,
      upload_etag: started.upload_etag,
      sha256,
    };

    try {
      const receipt = await this.uploadArtifact(appId, started.version_id, openBody(), {
        upload_etag: started.upload_etag,
        generation: started.generation,
      });
      handle.version_etag = receipt.version_etag || handle.version_etag;
      handle.upload_etag = receipt.upload_etag || handle.upload_etag;
    } catch (err) {
      await this.refreshUploadHandle(appId, handle);
      throw withUploadHandle(err, handle);
    }

    handle.step = "complete";
    let queued: HostedApplicationVersionQueued;
    try {
      queued = await this.completeVersion(
        appId,
        started.version_id,
        { upload_id: started.upload_id, sha256, generation: started.generation },
        { if_match: handle.version_etag },
      );
    } catch (err) {
      await this.refreshUploadHandle(appId, handle);
      throw withUploadHandle(err, handle);
    }
    return { ...queued, version_id: started.version_id };
  }

  /**
   * Best effort: put the version's current etags and generation into `handle`. The platform moves them when
   * it accepts a transfer, before the bytes arrive, so the ones from the start no longer match after a
   * failed transfer. A failed read leaves the handle as it was.
   */
  private async refreshUploadHandle(
    appId: string,
    handle: HostedApplicationUploadHandle,
  ): Promise<void> {
    try {
      const version = await this.readVersion(appId, handle.version_id, { timeout: POLL_REQUEST_CAP_MS });
      if (version.etag) handle.version_etag = version.etag;
      if (version.upload?.etag) handle.upload_etag = version.upload.etag;
      if (version.upload?.generation !== undefined) handle.generation = version.upload.generation;
    } catch {
      // The caller can read the version itself.
    }
  }

  /**
   * Poll a version until validation settles; `timeout` and `interval` are in seconds.
   *
   * Polling continues while the version is queued or validating, or failed with a retryable code and fewer
   * than 3 retries. The report is read for `awaiting_configuration`, `failed` and `rejected`. Each read waits
   * at most 30 seconds and never past the deadline. Until the deadline, a read that fails in passing is
   * repeated after `interval`: a busy service (429/503, after `max(interval, retry-after)`), a gateway error
   * (502/504), or no answer at all (a dropped connection or a timeout). A missing version and every other
   * error propagate. Past the deadline it raises `ValidationTimeoutError`, with the last such failure as its
   * `cause`.
   */
  async waitForValidation(
    appId: string,
    versionId: string,
    options: HostedApplicationWaitOptions = {},
  ): Promise<HostedApplicationValidationOutcome> {
    const { timeout = 1200, interval = 5 } = options;
    const deadline = Date.now() + timeout * 1000;
    const pause = (ms: number) => sleep(Math.max(0, Math.min(ms, deadline - Date.now())));
    let lastFailure: unknown;

    for (;;) {
      const remaining = deadline - Date.now();
      if (remaining <= 0) {
        throw new ValidationTimeoutError(
          `Validation of version ${versionId} did not settle in ${timeout}s`,
          lastFailure === undefined ? {} : { cause: lastFailure },
        );
      }
      const cap = { timeout: Math.min(remaining, POLL_REQUEST_CAP_MS) };
      try {
        const version = await this.readVersion(appId, versionId, cap);
        if (stillValidating(version)) {
          await pause(interval * 1000);
          continue;
        }
        const state = version.validation_state;
        if (state === "awaiting_configuration" || state === "failed" || state === "rejected") {
          const report = await this.send<HostedApplicationValidationReport>("get", {
            path: hostedPath(appId, "versions", versionId, "validation"),
            config: cap,
          });
          return { version, report };
        }
        return { version };
      } catch (err) {
        if (!isPassingReadFailure(err)) throw err;
        lastFailure = err;
        const wait = err instanceof ServiceBusyError ? Math.max(interval, err.retryAfter ?? 0) : interval;
        await pause(wait * 1000);
      }
    }
  }

  /**
   * Stream the original artifact of a version (the live one when `versionId` is omitted).
   *
   * `connect_timeout` (seconds, default 10) bounds the wait for the response; `idle_timeout` (seconds,
   * default 60) destroys the stream with an error when no bytes arrive for that long. A refused 404 is
   * classified with at most two reads, see `classifyDownloadNotFound`.
   */
  async downloadOriginal(
    appId: string,
    versionId?: string,
    options: { connect_timeout?: number; idle_timeout?: number } = {},
  ): Promise<HostedApplicationDownload> {
    const { connect_timeout = 10, idle_timeout = 60 } = options;
    const path =
      versionId === undefined
        ? hostedPath(appId, "original")
        : hostedPath(appId, "versions", versionId, "original");
    let result: Awaited<ReturnType<ApiRequestHandler["getStream"]>>;
    try {
      result = await this.api.getStream(path, { timeout: connect_timeout * 1000 });
    } catch (err) {
      if (!(err instanceof ApiError)) throw err;
      const mapped = toHostedError(err);
      if (mapped instanceof HostedAppNotFoundError) {
        throw await this.classifyDownloadNotFound(appId, versionId, mapped, err);
      }
      throw mapped;
    }
    const { headers } = result;
    const length = headers["content-length"];
    return {
      stream: guardIdle(result.stream, idle_timeout * 1000),
      filename: parseContentDisposition(headers["content-disposition"]),
      content_type: headers["content-type"] ?? "",
      content_length: length !== undefined && /^\d+$/.test(length.trim()) ? Number(length) : undefined,
    };
  }

  /**
   * Name why a download got a 404: no readable application, a caller without the `write` ability, no live
   * version, or a version that cannot be downloaded. A failed lookup keeps the plain 404.
   */
  private async classifyDownloadNotFound(
    appId: string,
    versionId: string | undefined,
    notFound: HostedAppNotFoundError,
    original: ApiError,
  ): Promise<HostedAppNotFoundError> {
    const options = {
      code: notFound.code,
      details: notFound.details,
      statusCode: 404,
      response: notFound.response,
      body: notFound.body,
      request: notFound.request,
      headers: notFound.headers,
      retryAfter: notFound.retryAfter,
      cause: original,
    };
    try {
      const app = await this.getApplication(appId);
      if (!canWriteApp(app)) {
        return new NotManagerError("Only a manager of the application can download its original", options);
      }
      if (versionId === undefined && app.has_active_version === false) {
        return new NoLiveVersionError("The application has no live version", options);
      }
      const id = versionId ?? app.active_version_id ?? undefined;
      if (id !== undefined) {
        const version = await this.getVersion(appId, id);
        if (
          ["failed", "canceled", "rejected"].includes(version.validation_state) ||
          version.security_state === "blocked" ||
          version.can_download === false
        ) {
          return new VersionNotDownloadableError("The version cannot be downloaded", options);
        }
      }
    } catch {
      // A failed lookup (the app read included) leaves the download's own 404.
    }
    return new HostedAppNotFoundError(notFound.message, options);
  }

  /** Send the artifact bytes of a started version; the target comes from `startVersion`. */
  async uploadArtifact(
    appId: string,
    versionId: string,
    body: Buffer | Readable,
    target: HostedApplicationArtifactTarget,
  ): Promise<HostedApplicationUploadReceipt> {
    return this.send(
      "put",
      {
        path: hostedPath(appId, "versions", versionId, "artifact"),
        data: body,
        config: UNCAPPED_BODY,
      },
      { kind: "artifact", ifMatch: target.upload_etag, generation: target.generation },
    );
  }

  /** Finish an upload and queue the version for validation. */
  async completeVersion(
    appId: string,
    versionId: string,
    request: HostedApplicationVersionCompleteRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionQueued> {
    return this.send(
      "post",
      {
        path: hostedPath(appId, "versions", versionId, "complete"),
        data: {
          upload_id: request.upload_id,
          sha256: request.sha256,
          generation: request.generation,
        },
      },
      { kind: "json", options, revision: this.versionRevision(appId, versionId) },
    );
  }

  /** One version with its validation state. */
  async getVersion(appId: string, versionId: string): Promise<HostedApplicationVersion> {
    return this.readVersion(appId, versionId);
  }

  private async readVersion(
    appId: string,
    versionId: string,
    config?: Record<string, unknown>,
  ): Promise<HostedApplicationVersion> {
    return this.send("get", { path: hostedPath(appId, "versions", versionId), config });
  }

  /** The local refusal of `startVersion`: type and size against the account's capabilities. */
  private async checkUploadAllowed(request: HostedApplicationVersionStartRequest): Promise<void> {
    const capabilities = await this.capabilities();
    if (!capabilities.create) return;
    const kind = artifactKindOf(request.filename);
    if (request.artifact_kind !== kind) {
      throw new UnsupportedArtifactError(
        `"${request.filename}" is a ${kind} file but the artifact kind is ${request.artifact_kind}`,
      );
    }
    const limits = capabilities.limits ?? {};
    if (Object.keys(limits).length === 0) return;
    const limit = limits[`${kind}_bytes`];
    if (typeof limit !== "number") {
      throw new HostedAppError(`The capabilities carry no size limit for ${kind} files`, {
        code: "LIMITS_UNAVAILABLE",
      });
    }
    if (request.byte_size > limit) {
      throw new UploadTooLargeError(
        `The ${kind} artifact is ${request.byte_size} bytes; the limit is ${limit} bytes`,
      );
    }
  }

  /** The versions of an application, newest first. */
  async listVersions(
    appId: string,
    params: HostedApplicationVersionListParams = {},
  ): Promise<HostedApplicationVersionList> {
    const page = parseHostedInput(hostedApplicationVersionListParamsSchema, params, "version list parameters");
    return this.send("get", { path: hostedPath(appId, "versions"), params: omitUndefined(page) });
  }

  /** The validation report of a version. */
  async getVersionValidation(
    appId: string,
    versionId: string,
    params: HostedApplicationValidationParams = {},
  ): Promise<HostedApplicationValidationReport> {
    return this.send("get", {
      path: hostedPath(appId, "versions", versionId, "validation"),
      params: omitUndefined({ ...params }),
    });
  }

  /** Choose the site root and entry page of a version that awaits configuration. */
  async configureVersion(
    appId: string,
    versionId: string,
    request: HostedApplicationVersionConfiguration,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionQueued> {
    return this.send(
      "put",
      {
        path: hostedPath(appId, "versions", versionId, "configuration"),
        data: {
          site_root: request.site_root,
          entrypoint_path: request.entrypoint_path,
          routing_mode: request.routing_mode,
          candidate_manifest_digest: request.candidate_manifest_digest,
          configuration_revision: request.configuration_revision,
        },
      },
      { kind: "json", options, revision: this.versionRevision(appId, versionId) },
    );
  }

  /** Make an accepted version the live version that recipients open. */
  async activate(
    appId: string,
    request: HostedApplicationActivateRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplication> {
    return this.send(
      "post",
      { path: hostedPath(appId, "activate"), data: { version_id: request.version_id } },
      { kind: "json", options, revision: this.appRevision(appId) },
    );
  }

  /** Cancel a version that is not accepted, canceled or rejected yet. */
  async cancelVersion(
    appId: string,
    versionId: string,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionQueued> {
    return this.send(
      "post",
      { path: hostedPath(appId, "versions", versionId, "cancel"), data: {} },
      { kind: "json", options, revision: this.versionRevision(appId, versionId) },
    );
  }

  /** Queue the validation of a failed version again. */
  async retryVersion(
    appId: string,
    versionId: string,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionQueued> {
    return this.send(
      "post",
      { path: hostedPath(appId, "versions", versionId, "retry"), data: {} },
      { kind: "json", options, revision: this.versionRevision(appId, versionId) },
    );
  }

  /**
   * Restart the upload of a version; send the artifact again with the returned target.
   *
   * When `generation` or `if_match` is missing, the version is read once and its `upload` supplies them;
   * `idempotency_key` needs `if_match`, as for every change that reads the revision.
   */
  async resetUpload(
    appId: string,
    versionId: string,
    request: HostedApplicationUploadResetRequest = {},
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionStart> {
    // The key and its If-Match are checked before the read, so a malformed key sends nothing.
    const key = resolveIdempotencyKey(options.idempotency_key);
    requireIfMatchWithKey(options);
    let generation = request.generation;
    let ifMatch = options.if_match;
    if (generation === undefined || ifMatch === undefined) {
      const { upload } = await this.getVersion(appId, versionId);
      if (!upload?.etag || upload.generation === undefined) {
        throw new HostedAppError("The version has no upload to reset", {
          idempotencyKey: key,
          ifMatch,
        });
      }
      generation ??= upload.generation;
      ifMatch ??= upload.etag;
    }
    return this.send(
      "post",
      { path: hostedPath(appId, "versions", versionId, "reset-upload"), data: { generation } },
      { kind: "json", options: { if_match: ifMatch, idempotency_key: key } },
    );
  }

  private appRevision(appId: string): () => Promise<string | null | undefined> {
    return async () => {
      const app = await this.getApplication(appId);
      return managesApp(app) ? app.etag : undefined;
    };
  }

  /**
   * The version's `etag`. Versions are shown to managers only (anyone else gets a 404), and every version
   * answer carries an `etag`, in every state; so the missing one that `send()` reports as `NotManagerError`
   * would come only from an answer that breaks that contract.
   */
  private versionRevision(
    appId: string,
    versionId: string,
  ): () => Promise<string | null | undefined> {
    return async () => (await this.getVersion(appId, versionId)).etag;
  }

  /**
   * The only path to the transport. A non-GET is a write: it gets its Content-Type, its key and If-Match
   * as `write` says, and the client marker once. Every `ApiError` becomes a hosted error that carries the
   * key and If-Match sent; other errors pass through untouched.
   */
  private async send<T>(method: HostedMethod, call: HostedCall, write?: HostedWrite): Promise<T> {
    const config = call.config ?? {};
    if (method === "get") {
      try {
        return await this.api.get<T>(call.path, call.params, config);
      } catch (err) {
        throw err instanceof ApiError ? toHostedError(err) : err;
      }
    }

    const guard: HostedWrite = write ?? { kind: "json" };
    const headers: Record<string, string> = {};
    let idempotencyKey: string | undefined;
    let ifMatch: string | undefined;
    if (guard.kind === "artifact") {
      ifMatch = guard.ifMatch;
      headers["Content-Type"] = "application/octet-stream";
      headers[IF_MATCH_HEADER] = ifMatch;
      headers[UPLOAD_GENERATION_HEADER] = String(guard.generation);
    } else {
      idempotencyKey = resolveIdempotencyKey(guard.options?.idempotency_key);
      if (guard.revision) requireIfMatchWithKey(guard.options);
      ifMatch = guard.options?.if_match;
      if (ifMatch === undefined && guard.revision) {
        ifMatch = (await guard.revision()) ?? undefined;
        if (!ifMatch) {
          throw new NotManagerError("Only a manager of the application can change it", {
            idempotencyKey,
          });
        }
      }
      headers["Content-Type"] = "application/json";
      headers[IDEMPOTENCY_KEY_HEADER] = idempotencyKey;
      if (ifMatch !== undefined) headers[IF_MATCH_HEADER] = ifMatch;
    }
    if (this.clientMarker !== undefined) headers[CLIENT_MARKER_HEADER] = this.clientMarker;

    try {
      if (method === "delete") return await this.api.delete<T>(call.path, config, headers);
      return await this.api[method]<T>(call.path, call.data, config, headers);
    } catch (err) {
      throw err instanceof ApiError ? toHostedError(err, { idempotencyKey, ifMatch }) : err;
    }
  }
}

/**
 * Destroy `source` when no bytes arrive for `ms`, without reading it before the caller does.
 *
 * A real response gets the socket idle timer through `setTimeout`. Any other readable is piped into a
 * `PassThrough` whose timer restarts on every chunk and stands still while the caller is behind.
 * Errors and destruction travel both ways, so no socket is left open.
 */
function guardIdle(source: Readable, ms: number): Readable {
  const idleError = () => new Error(`Download idle: no data received for ${ms / 1000} seconds`);
  const withTimer = source as Readable & { setTimeout?: (ms: number, cb: () => void) => unknown };
  if (typeof withTimer.setTimeout === "function") {
    withTimer.setTimeout(ms, () => source.destroy(idleError()));
    source.on("error", () => source.destroy());
    return source;
  }
  const out = new PassThrough();
  let timer: NodeJS.Timeout | undefined;
  const arm = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (out.writableNeedDrain) arm();
      else out.destroy(idleError());
    }, ms);
    timer.unref?.();
  };
  source.on("data", arm);
  source.on("error", (err) => out.destroy(err));
  out.on("close", () => {
    clearTimeout(timer);
    source.destroy();
  });
  source.pipe(out);
  arm();
  return out;
}

/** True while a version is still in validation, or failed in a way the backend retries by itself. */
function stillValidating(version: HostedApplicationVersion): boolean {
  const state = version.validation_state;
  if (state === "queued" || state === "validating") return true;
  if (state !== "failed") return false;
  const details = version.job?.details;
  return (
    details?.error_code !== undefined &&
    RETRYABLE_VALIDATION_CODES.has(details.error_code) &&
    (details.retry_count ?? 0) < MAX_VALIDATION_RETRIES
  );
}

/**
 * True for a read worth repeating while a wait lasts: a busy service (429/503), a gateway error (502/504),
 * or no answer at all. The transport reports a dropped connection or a timeout as 500 without headers, so
 * a real 500 answer is not repeated.
 */
function isPassingReadFailure(err: unknown): boolean {
  if (err instanceof ServiceBusyError) return true;
  if (!(err instanceof ApiError)) return false;
  if (err.statusCode === 502 || err.statusCode === 504) return true;
  return err.statusCode === 500 && err.headers === undefined;
}

/** Attach the position of a partial upload to the error and return it; foreign errors are wrapped. */
function withUploadHandle(err: unknown, handle: HostedApplicationUploadHandle): AnyHostedError {
  const position = { ...handle };
  if (err instanceof HostedAppError) {
    err.uploadHandle = position;
    return err;
  }
  const message = err instanceof Error ? err.message : String(err);
  return new HostedAppError(`Upload failed at step ${handle.step}: ${message}`, {
    cause: err,
    uploadHandle: position,
  });
}
