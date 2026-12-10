import { WorkflowMapper } from "../mappers/workflow.mapper";
import type { AnyJson, PaginatedResponse, AuthConfig } from "../models/common";
import { ApiError, ContractValidationError } from "../exceptions";
import type { ContractCoverage, ContractIssue, Workflow, WorkflowResponse, WorkflowSaveResult } from "../models/workflow";
import {
  WorkflowCreateParamsSchema,
  WorkflowDryRunParamsSchema,
  type WorkflowDryRunParams,
  type WorkflowSaveOptions,
  type WorkflowCreateParams,
  WorkflowEvaluationParamsSchema,
  type WorkflowEvaluationParams,
  WorkflowListParamsSchema,
  type WorkflowListParams,
  WorkflowUpdateParamsSchema,
  type WorkflowUpdateParams,
} from "../schemas/workflow";
import { ApiRequestHandler } from "../utils/http";
import { WorkflowExecutionService } from "./workflow_execution";

export class WorkflowService {
  private api: ApiRequestHandler;

  constructor(config: AuthConfig) {
    this.api = new ApiRequestHandler(config);
  }

  /**
   * Get list of prebuilt workflows.
   */
  async getPrebuilt(): Promise<Workflow[]> {
    const response = await this.api.get<WorkflowResponse[]>("/v1/workflows/prebuilt");
    const prebuiltItems = Array.isArray(response) ? response : [];
    return prebuiltItems.map(WorkflowMapper.mapWorkflowResponse);
  }

  /**
   * Create a new workflow. With `typedErrors` a contract validation failure
   * throws ContractValidationError.
   */
  async create(
    _params: WorkflowCreateParams,
    options: WorkflowSaveOptions = {},
  ): Promise<WorkflowSaveResult> {
    const params = WorkflowCreateParamsSchema.parse(_params);
    return this.save("post", "/v1/workflows", params, options.typedErrors === true);
  }

  /**
   * Update an existing workflow. With `typedErrors` a contract validation
   * failure throws ContractValidationError.
   */
  async update(
    workflowId: string,
    _params: WorkflowUpdateParams,
    options: WorkflowSaveOptions = {},
  ): Promise<WorkflowSaveResult> {
    const params = WorkflowUpdateParamsSchema.parse(_params);
    return this.save("put", `/v1/workflows/${workflowId}`, params, options.typedErrors === true);
  }

  /**
   * Validate a workflow configuration without saving it. Always sends
   * error_format=json. A 404 may mean the backend is older and has no
   * validate endpoint.
   */
  async dryRun(_params: WorkflowDryRunParams): Promise<WorkflowSaveResult> {
    const params = WorkflowDryRunParamsSchema.parse(_params);
    return this.save("post", "/v1/workflows/validate", params, true);
  }

  private async save(
    method: "post" | "put",
    path: string,
    body: unknown,
    typedErrors: boolean,
  ): Promise<WorkflowSaveResult> {
    let response: Record<string, unknown>;
    try {
      response = typedErrors
        ? await this.api[method]<Record<string, unknown>>(path, body, {
            params: { error_format: "json" },
          })
        : await this.api[method]<Record<string, unknown>>(path, body);
    } catch (error) {
      const typed = typedErrors && error instanceof ApiError ? toContractError(error) : undefined;
      throw typed ?? error;
    }
    return WorkflowMapper.mapSaveResult(response ?? {});
  }

  /**
   * List workflows with filtering and pagination support.
   */
  async list(_params: WorkflowListParams = {}): Promise<Workflow[]> {
    const params = WorkflowListParamsSchema.parse(_params);

    const queryParams: Record<string, number | string> = {
      page: params.page,
      per_page: params.per_page,
    };

    const filters: Record<string, string | string[]> = {};
    if (params.projects?.length) filters.project = params.projects;
    if (params.search) filters.name = params.search;
    if (Object.keys(filters).length)
      queryParams.filters = JSON.stringify(filters);

    const workflows = await this.api.get<PaginatedResponse<WorkflowResponse>>(
      "/v1/workflows",
      queryParams,
    );

    const items = Array.isArray(workflows?.data) ? workflows.data : [];
    return items.map(WorkflowMapper.mapWorkflowResponse);
  }

  /**
   * Get workflow by ID.
   */
  async get(workflowId: string): Promise<Workflow> {
    const response = await this.api.get<WorkflowResponse>(`/v1/workflows/id/${workflowId}`);
    return WorkflowMapper.mapWorkflowResponse(response);
  }

  /**
   * Delete a workflow by ID.
   */
  async delete(workflowId: string): Promise<AnyJson> {
    return this.api.delete(`/v1/workflows/${workflowId}`);
  }

  /**
   * Run a workflow by ID.
   *
   * `disableCache` turns provider prompt caching off for the workflow's agent LLM calls;
   * left undefined, it is not sent and the server default (false) applies.
   */
  async run(
    workflowId: string,
    userInput?: string | Record<string, unknown> | unknown[] | number | boolean,
    fileName?: string,
    sessionId?: string,
    propagateHeaders?: boolean,
    headers?: Record<string, string>,
    tags?: string[],
    disableCache?: boolean,
  ): Promise<AnyJson> {
    return this.executions(workflowId).create(
      userInput,
      fileName,
      sessionId,
      propagateHeaders,
      headers,
      tags,
      disableCache,
    );
  }

  /**
   * Evaluate a workflow with a dataset.
   */
  async evaluate(workflowId: string, _params: WorkflowEvaluationParams): Promise<AnyJson> {
    const params = WorkflowEvaluationParamsSchema.parse(_params);
    return this.api.post(`/v1/workflows/${workflowId}/evaluate`, params);
  }

  /**
   * Get workflow execution service for the specified workflow.
   */
  executions(workflowId: string): WorkflowExecutionService {
    return new WorkflowExecutionService(this.api, workflowId);
  }
}

function toContractError(error: ApiError): ContractValidationError | undefined {
  if (error.statusCode !== 400) return undefined;
  const body = error.body as
    | { error?: { message?: unknown; details?: Record<string, unknown> } }
    | null
    | undefined;
  const inner = body?.error;
  const details = inner?.details;
  if (!details || typeof details !== "object" || details.error_type !== "contract_validation") {
    return undefined;
  }
  if (!Array.isArray(details.errors)) return undefined;
  const text = [details.message, inner?.message, error.message].find(
    (v): v is string => typeof v === "string" && v.length > 0,
  );
  return new ContractValidationError(
    text ?? "Contract validation failed",
    {
      errors: details.errors as ContractIssue[],
      warnings: Array.isArray(details.warnings) ? (details.warnings as ContractIssue[]) : [],
      coverage: (details.coverage as ContractCoverage | null | undefined) || null,
      warnings_truncated: typeof details.warnings_truncated === "number" ? details.warnings_truncated : 0,
    },
    error,
  );
}
