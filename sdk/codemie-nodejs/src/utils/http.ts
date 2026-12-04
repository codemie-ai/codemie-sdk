import { Agent } from "node:https";
import type { Readable } from "node:stream";
import axios from "axios";
import type { AxiosError, AxiosInstance, AxiosResponse } from "axios/index";
import type FormData from "form-data";
import { ApiError, NotFoundError } from "../exceptions";
import type { AuthConfig } from "../models/common";

export interface ApiResponse<T> {
  data: T;
}

/** Upper bound on how much of a streamed error body is read before it is discarded. */
const MAX_STREAMED_ERROR_BYTES = 64 * 1024;

/**
 * Upper bound, in ms, on reading a streamed error body. axios settles a stream response at its headers,
 * so a request without its own timeout would otherwise wait forever on a body that stalls.
 */
const STREAMED_ERROR_READ_MS = 10_000;

export interface StreamResult {
  stream: Readable;
  status: number;
  headers: Record<string, string>;
}

export interface StreamOptions {
  params?: Record<string, unknown>;
  headers?: Record<string, string>;
  timeout?: number;
}

function flattenHeaders(raw: unknown): Record<string, string> {
  const source =
    raw && typeof (raw as { toJSON?: unknown }).toJSON === "function"
      ? (raw as { toJSON: () => Record<string, unknown> }).toJSON()
      : ((raw as Record<string, unknown> | undefined) ?? {});
  const flat: Record<string, string> = {};
  for (const [name, value] of Object.entries(source)) {
    if (value === undefined || value === null) continue;
    flat[name.toLowerCase()] = Array.isArray(value) ? value.join(", ") : String(value);
  }
  return flat;
}

function parseRetryAfter(value: string | undefined): number | undefined {
  if (!value) return undefined;
  const trimmed = value.trim();
  if (/^\d+$/.test(trimmed)) return Number(trimmed);
  const when = Date.parse(trimmed);
  if (Number.isNaN(when)) return undefined;
  return Math.max(0, Math.ceil((when - Date.now()) / 1000));
}

/** Reads at most `limit` bytes within `timeoutMs`; a larger, failed or stalled body counts as truncated. */
function readBoundedBody(
  stream: Readable,
  limit: number,
  timeoutMs: number,
): Promise<{ text: string; truncated: boolean }> {
  return new Promise((resolve) => {
    const chunks: Buffer[] = [];
    let size = 0;
    let settled = false;
    const finish = (truncated: boolean) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      stream.destroy();
      resolve({ text: Buffer.concat(chunks).toString("utf8"), truncated });
    };
    const timer = setTimeout(() => finish(true), timeoutMs);
    stream.on("data", (chunk: Buffer | string) => {
      const buf = typeof chunk === "string" ? Buffer.from(chunk) : chunk;
      size += buf.length;
      if (size > limit) {
        finish(true);
        return;
      }
      chunks.push(buf);
    });
    stream.on("end", () => finish(false));
    stream.on("error", () => finish(true));
    stream.on("close", () => finish(false));
  });
}

function requestPath(url: string | undefined): string | undefined {
  if (!url) return undefined;
  try {
    return new URL(url, "https://request.invalid").pathname;
  } catch {
    return undefined;
  }
}

/**
 * Convert cookies object to cookie string format.
 * Example: {key1: "value1", key2: "value2"} => "key1=value1; key2=value2"
 */
export function formatCookies(cookies: Record<string, string>): string {
  return Object.entries(cookies)
    .map(([key, value]) => `${key}=${value}`)
    .join("; ");
}

export class ApiRequestHandler {
  private client: AxiosInstance;

  constructor(config: AuthConfig) {
    const { apiDomain, token, verifySSL = true, cookies = {}, tokenGetter } = config;

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };

    // Use Cookie header if cookies are provided, otherwise use Bearer token
    if (Object.keys(cookies).length > 0) {
      headers.Cookie = formatCookies(cookies);
    } else if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    this.client = axios.create({
      baseURL: apiDomain.replace(/\/$/, ""), // Remove trailing slash
      validateStatus: (status: number) => status < 400,
      headers,
      httpsAgent: new Agent({
        rejectUnauthorized: verifySSL,
      }),
    });

    this.client.interceptors.response.use(
      (response: AxiosResponse) => response,
      (error: AxiosError) =>
        error.response && error.config?.responseType === "stream"
          ? this.processStreamedFailure(error)
          : this.processFailedResponse(error),
    );

    if (tokenGetter) {
      this.client.interceptors.request.use(async (requestConfig) => {
        const freshToken = await tokenGetter();
        requestConfig.headers.Authorization = `Bearer ${freshToken}`;
        return requestConfig;
      });
    }
  }

  private async send<T>(
    method: "get" | "post" | "put" | "patch" | "delete",
    path: string,
    config: Record<string, unknown> = {},
  ): Promise<{ status: number; headers: Record<string, string>; data: T }> {
    const response = await this.client.request<T>({
      method,
      url: path,
      ...config,
    });
    return { status: response.status, headers: flattenHeaders(response.headers), data: response.data };
  }

  private async request<T>(
    method: "get" | "post" | "put" | "patch" | "delete",
    path: string,
    config: Record<string, unknown> = {},
  ): Promise<T> {
    return (await this.send<T>(method, path, config)).data;
  }

  /**
   * Merge extra headers into the request (used for X-* propagation)
   */
  private withHeaders(config: Record<string, unknown> = {}, extraHeaders?: Record<string, string>) {
    if (!extraHeaders || Object.keys(extraHeaders).length === 0) return config;
    const headers = (config.headers as Record<string, string> | undefined) ?? {};
    return { ...config, headers: { ...headers, ...extraHeaders } };
  }

  async get<T>(
    path: string,
    params?: Record<string, unknown>,
    config: Record<string, unknown> = {},
    extraHeaders?: Record<string, string>,
  ): Promise<T> {
    return this.request<T>("get", path, this.withHeaders({ ...config, params }, extraHeaders));
  }

  async post<T>(
    path: string,
    data?: unknown,
    config: Record<string, unknown> = {},
    extraHeaders?: Record<string, string>,
  ): Promise<T> {
    return this.request<T>("post", path, this.withHeaders({ ...config, data }, extraHeaders));
  }

  async put<T>(
    path: string,
    data?: unknown,
    config: Record<string, unknown> = {},
    extraHeaders?: Record<string, string>,
  ): Promise<T> {
    return this.request<T>("put", path, this.withHeaders({ ...config, data }, extraHeaders));
  }

  async patch<T>(
    path: string,
    data?: unknown,
    config: Record<string, unknown> = {},
    extraHeaders?: Record<string, string>,
  ): Promise<T> {
    return this.request<T>("patch", path, this.withHeaders({ ...config, data }, extraHeaders));
  }

  async postMultipart<T>(
    url: string,
    formData: FormData,
    params?: Record<string, unknown>,
  ): Promise<T> {
    const response = await this.client.post<T>(url, formData, {
      headers: {
        "Content-Type": "multipart/form-data",
      },
      params,
    });
    return response.data;
  }

  async delete<T>(
    path: string,
    config: Record<string, unknown> = {},
    extraHeaders?: Record<string, string>,
  ): Promise<T> {
    return this.request<T>("delete", path, this.withHeaders(config, extraHeaders));
  }

  /** GET that returns the unread response stream together with its status and headers. */
  async getStream(path: string, opts: StreamOptions = {}): Promise<StreamResult> {
    const config: Record<string, unknown> = { params: opts.params, responseType: "stream" };
    if (opts.timeout !== undefined) config.timeout = opts.timeout;
    const { status, headers, data } = await this.send<Readable>(
      "get",
      path,
      this.withHeaders(config, opts.headers),
    );
    return { stream: data, status, headers };
  }

  async stream(
    path: string,
    data?: unknown,
    config: Record<string, unknown> = {},
  ): Promise<AxiosResponse> {
    return this.client.post(path, data, {
      ...config,
      responseType: "stream",
    });
  }

  /** Reads a small, bounded error body from a streamed response, then builds the usual error. */
  private async processStreamedFailure(error: AxiosError): Promise<never> {
    const response = error.response as AxiosResponse;
    const stream = response.data as Readable | undefined;
    let parsed: unknown;
    if (stream && typeof stream.on === "function") {
      const { text, truncated } = await readBoundedBody(
        stream,
        MAX_STREAMED_ERROR_BYTES,
        STREAMED_ERROR_READ_MS,
      );
      if (!truncated) {
        try {
          parsed = JSON.parse(text);
        } catch {
          parsed = undefined;
        }
      }
    }
    response.data = parsed;
    return this.processFailedResponse(error);
  }

  private processFailedResponse(error: AxiosError): never {
    const response = error.response;
    const headers = response ? flattenHeaders(response.headers) : undefined;
    const retryAfter = parseRetryAfter(headers?.["retry-after"]);
    // Connection failures keep the historical 500 so `statusCode >= 500` retry checks still match;
    // the underlying cause is exposed via `request.code`.
    const status = response?.status ?? 500;
    const data = response?.data;
    const isObjectBody = typeof data === "object" && data !== null && !Array.isArray(data);
    const payload = isObjectBody ? (data as Record<string, unknown>) : {};
    const detail = typeof payload.error === "object" && payload.error !== null
      ? payload.error as Record<string, unknown>
      : payload;
    const errorMessage = [detail.message, detail.detail, detail.details, detail.help]
      .filter((value): value is string => typeof value === "string" && value.length > 0)
      .join(". ");
    const requestId = response?.headers?.["x-request-id"] ?? response?.headers?.["x-correlation-id"];
    const request = {
      method: error.config?.method?.toUpperCase(),
      // URL removes credentials, origin, query parameters and fragment from diagnostics.
      path: requestPath(error.config?.url),
      requestId: typeof requestId === "string" ? requestId : undefined,
      code: error.code,
    };

    if (status === 404) {
      throw new NotFoundError("Resource", request.path || "unknown", {
        message: errorMessage || undefined,
        response: payload,
        body: data,
        request,
        headers,
        retryAfter,
      });
    }

    if (status === 422) {
      // Validation error returns different structure (details instead of detail)
      const validationDetails = typeof detail.details === "object" ? JSON.stringify(detail.details) : undefined;
      throw new ApiError([errorMessage, validationDetails].filter(Boolean).join(". ") || "Validation error", status, payload, request, data, headers, retryAfter);
    }

    throw new ApiError(
      errorMessage || (typeof data === "string" && data) || error.message || "API request failed",
      status,
      payload,
      request,
      data,
      headers,
      retryAfter,
    );
  }
}
