import type { Readable } from "node:stream";
import { ApiError } from "../exceptions/exceptions";
import { HostedAppError, NotManagerError, toHostedError } from "../exceptions/hosted";
import type { AuthConfig } from "../models/common";
import type {
  HostedApplication,
  HostedApplicationActivateRequest,
  HostedApplicationArtifactTarget,
  HostedApplicationCapabilities,
  HostedApplicationCreateRequest,
  HostedApplicationDeletion,
  HostedApplicationList,
  HostedApplicationListParams,
  HostedApplicationUpdateRequest,
  HostedApplicationUploadReceipt,
  HostedApplicationUploadResetRequest,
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
  CLIENT_MARKER_HEADER,
  HOSTED_BASE,
  IDEMPOTENCY_KEY_HEADER,
  IF_MATCH_HEADER,
  UPLOAD_GENERATION_HEADER,
  definedOnly,
  hostedPath,
  managesApp,
  resolveIdempotencyKey,
  validateClientMarker,
} from "../utils/hosted";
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

/**
 * Hosted static applications: catalog, metadata and the steps of a new version.
 *
 * Every write carries an Idempotency-Key: pass `idempotency_key` to repeat a request safely, or a fresh
 * key is generated per call. Changes to an existing application or version carry its `etag` as If-Match:
 * pass `if_match`, or the service reads the current one first. A failed write exposes the key and the
 * If-Match it sent, so it can be retried with the same values.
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

  /** List the applications the caller may open; unset filters are not sent. */
  async listApplications(params: HostedApplicationListParams = {}): Promise<HostedApplicationList> {
    return this.send("get", {
      path: HOSTED_BASE,
      params: definedOnly(params),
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
    return this.send(
      "post",
      { path: HOSTED_BASE, data: definedOnly(request) },
      { kind: "json", options: { idempotency_key: options.idempotency_key } },
    );
  }

  /** Change the metadata of an application; only the values given are sent. */
  async updateApplication(
    appId: string,
    changes: HostedApplicationUpdateRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplication> {
    return this.send(
      "patch",
      { path: hostedPath(appId), data: definedOnly(changes) },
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

  /** Start a new version; upload its artifact next with `uploadArtifact`. */
  async startVersion(
    appId: string,
    request: HostedApplicationVersionStartRequest,
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionStart> {
    return this.send(
      "post",
      { path: hostedPath(appId, "versions"), data: definedOnly(request) },
      { kind: "json", options, revision: this.appRevision(appId) },
    );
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
    return this.send("get", { path: hostedPath(appId, "versions", versionId) });
  }

  /** The versions of an application, newest first. */
  async listVersions(
    appId: string,
    params: HostedApplicationVersionListParams = {},
  ): Promise<HostedApplicationVersionList> {
    return this.send("get", { path: hostedPath(appId, "versions"), params: definedOnly(params) });
  }

  /** The validation report of a version. */
  async getVersionValidation(
    appId: string,
    versionId: string,
    params: HostedApplicationValidationParams = {},
  ): Promise<HostedApplicationValidationReport> {
    return this.send("get", {
      path: hostedPath(appId, "versions", versionId, "validation"),
      params: definedOnly(params),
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
   * When `generation` or `if_match` is missing, the version is read once and its `upload` supplies them.
   */
  async resetUpload(
    appId: string,
    versionId: string,
    request: HostedApplicationUploadResetRequest = {},
    options: HostedWriteOptions = {},
  ): Promise<HostedApplicationVersionStart> {
    // The key is checked before the read, so a malformed one sends nothing.
    const key = resolveIdempotencyKey(options.idempotency_key);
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
