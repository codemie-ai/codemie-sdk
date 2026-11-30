import { jest, describe, expect, it, beforeEach } from "@jest/globals";
import { WorkflowService } from "../../../src/services/workflow";
import { ApiRequestHandler } from "../../../src/utils/http";
import { PaginatedResponse } from "../../../src/models/common";
import { WorkflowMode, WorkflowModeType, WorkflowResponse } from "../../../src/models/workflow";
import {
  WorkflowCreateParams,
  WorkflowEvaluationParams,
  WorkflowUpdateParams,
} from "../../../src/schemas/workflow";
import { WorkflowExecutionService } from "../../../src/services/workflow_execution";
import { ApiError, NotFoundError, WorkflowValidationError } from "../../../src/exceptions";
import { omitKeys } from "../helpers";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

describe("WorkflowService", () => {
  const domain = "https://api.example.com";
  const token = "test-token";
  let service: WorkflowService;
  let apiHandler: jest.Mocked<ApiRequestHandler>;

  const mockWorkflow: WorkflowResponse = {
    id: "123",
    project: "test-project",
    name: "Test Workflow",
    description: "Test workflow description",
    yaml_config: "steps:\n  - name: step1\n    task: task1",
    mode: WorkflowMode.SEQUENTIAL as WorkflowModeType,
    shared: false,
    date: "2023-01-01",
    update_date: "2023-01-02",
    created_by: {
      username: "user1",
      name: "User One",
    },
  };

  beforeEach(() => {
    apiHandler = {
      client: {} as any,
      get: jest.fn(),
      post: jest.fn(),
      put: jest.fn(),
      delete: jest.fn(),
      stream: jest.fn(),
      request: jest.fn(),
      throwIfResponseError: jest.fn(),
    } as unknown as jest.Mocked<ApiRequestHandler>;

    service = new WorkflowService({ apiDomain: domain, token });
    (ApiRequestHandler as jest.Mock).mockImplementation(() => apiHandler);
  });

  describe("constructor", () => {
    it("should initialize with default SSL verification", () => {
      new WorkflowService({ apiDomain: domain, token });

      expect(ApiRequestHandler).toHaveBeenCalledWith({ apiDomain: domain, token });
    });

    it("should initialize with SSL verification disabled", () => {
      new WorkflowService({ apiDomain: domain, token, verifySSL: false });

      expect(ApiRequestHandler).toHaveBeenCalledWith({
        apiDomain: domain,
        token,
        verifySSL: false,
      });
    });
  });

  describe("getPrebuilt", () => {
    const prebuiltWorkflow: WorkflowResponse = {
      ...mockWorkflow,
      id: "1",
      name: "Prebuilt Workflow",
      shared: true,
      created_by: {
        username: "system",
        name: "System",
      },
    };

    it("should get list of prebuilt workflows", async () => {
      apiHandler.get.mockResolvedValue([prebuiltWorkflow]);

      const result = await service.getPrebuilt();

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/workflows/prebuilt");
      expect(result).toEqual([
        {
          ...omitKeys(prebuiltWorkflow, ["date"]),
          created_date: prebuiltWorkflow.date,
        },
      ]);
    });

    it("should handle empty prebuilt list", async () => {
      apiHandler.get.mockResolvedValue([]);

      const result = await service.getPrebuilt();
      expect(result).toEqual([]);
    });

    it("should handle API errors", async () => {
      const error = new ApiError("Failed to fetch prebuilt workflows");
      apiHandler.get.mockRejectedValue(error);
      await expect(service.getPrebuilt()).rejects.toThrow(error);
    });
  });

  describe("create", () => {
    const createRequest: WorkflowCreateParams = {
      project: "test-project",
      name: "New Workflow",
      description: "Test workflow description",
      yaml_config: "steps:\n  - name: step1\n    task: task1",
      mode: WorkflowMode.SEQUENTIAL as WorkflowModeType,
      shared: false,
    };

    it("should create a new workflow", async () => {
      const mockResponse = { id: "123", success: true };
      apiHandler.post.mockResolvedValue(mockResponse);

      const result = await service.create(createRequest);

      expect(apiHandler.post).toHaveBeenCalledWith("/v1/workflows", createRequest);
      expect(result).toEqual({ ...mockResponse, warnings: [], warnings_truncated: 0 });
    });

    it("should handle API errors during creation", async () => {
      const error = new ApiError("Creation failed");
      apiHandler.post.mockRejectedValue(error);
      await expect(service.create(createRequest)).rejects.toThrow(error);
    });
  });

  describe("update", () => {
    const updateRequest: WorkflowUpdateParams = {
      project: "test-project",
      name: "Updated Workflow",
      description: "Updated description",
      yaml_config: "steps:\n  - name: step1\n    task: updated-task",
      mode: WorkflowMode.AUTONOMOUS as WorkflowModeType,
      shared: true,
    };

    it("should update an existing workflow", async () => {
      const mockResponse = { success: true };
      apiHandler.put.mockResolvedValue(mockResponse);

      const result = await service.update("123", updateRequest);

      expect(apiHandler.put).toHaveBeenCalledWith("/v1/workflows/123", updateRequest);
      expect(result).toEqual({ ...mockResponse, warnings: [], warnings_truncated: 0 });
    });

    it("should handle API errors during update", async () => {
      const error = new ApiError("Update failed");
      apiHandler.put.mockRejectedValue(error);
      await expect(service.update("123", updateRequest)).rejects.toThrow(error);
    });

    it("should handle not found error", async () => {
      const error = new NotFoundError("Workflow", "123");
      apiHandler.put.mockRejectedValue(error);
      await expect(service.update("123", updateRequest)).rejects.toThrow(error);
    });
  });

  describe("evaluate", () => {
    const evaluateRequest: WorkflowEvaluationParams = {
      dataset_id: "dataset-123",
      experiment_name: "exp-1",
      max_concurrency: 2,
    };

    it("should evaluate a workflow", async () => {
      const mockResponse = { success: true };
      apiHandler.post.mockResolvedValue(mockResponse);

      const result = await service.evaluate("123", evaluateRequest);

      expect(apiHandler.post).toHaveBeenCalledWith(
        "/v1/workflows/123/evaluate",
        evaluateRequest,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should apply default max_concurrency", async () => {
      const mockResponse = { success: true };
      apiHandler.post.mockResolvedValue(mockResponse);

      const { dataset_id, experiment_name } = evaluateRequest;
      await service.evaluate("123", { dataset_id, experiment_name } as WorkflowEvaluationParams);

      expect(apiHandler.post).toHaveBeenCalledWith("/v1/workflows/123/evaluate", {
        dataset_id,
        experiment_name,
        max_concurrency: 1,
      });
    });

    it("should handle API errors during evaluation", async () => {
      const error = new ApiError("Evaluation failed");
      apiHandler.post.mockRejectedValue(error);
      await expect(service.evaluate("123", evaluateRequest)).rejects.toThrow(error);
    });

    it("should handle not found error", async () => {
      const error = new NotFoundError("Workflow", "123");
      apiHandler.post.mockRejectedValue(error);
      await expect(service.evaluate("123", evaluateRequest)).rejects.toThrow(error);
    });
  });

  describe("list", () => {
    const createMockResponse = (data: WorkflowResponse[]): PaginatedResponse<WorkflowResponse> => ({
      data,
      pagination: {
        total: data.length,
        page: 0,
        per_page: 10,
        pages: Math.ceil(data.length / 10),
      },
    });

    it("should list workflows with default parameters", async () => {
      const mockResponse = createMockResponse([mockWorkflow]);
      apiHandler.get.mockResolvedValue(mockResponse);

      const result = await service.list();

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/workflows", {
        page: 0, 
        per_page: 10,
      });
      expect(result).toEqual([
        {
          ...omitKeys(mockWorkflow, ["date"]),
          created_date: mockWorkflow.date,
        },
      ]);
    });

    it("should list workflows with projects filter", async () => {
      const mockResponse = createMockResponse([mockWorkflow]);
      apiHandler.get.mockResolvedValue(mockResponse);

      const projects = ["test-project", "another-project"];
      const result = await service.list({ page: 1, per_page: 20, projects });

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/workflows", {
        page: 1,
        per_page: 20,
        filters: JSON.stringify({ project: projects }),
      });
      expect(result).toEqual([
        {
          ...omitKeys(mockWorkflow, ["date"]),
          created_date: mockWorkflow.date,
        },
      ]);
    });

    it("should list workflows with search filter", async () => {
      const mockResponse = createMockResponse([mockWorkflow]);
      apiHandler.get.mockResolvedValue(mockResponse);

      const result = await service.list({ search: "test" });

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/workflows", {
        page: 0,
        per_page: 10,
        filters: JSON.stringify({ name: "test" }),
      });
      expect(result).toEqual([
        {
          ...omitKeys(mockWorkflow, ["date"]),
          created_date: mockWorkflow.date,
        },
      ]);
    });

    it("should handle empty list", async () => {
      const mockResponse = createMockResponse([]);
      apiHandler.get.mockResolvedValue(mockResponse);
      const result = await service.list();
      expect(result).toEqual([]);
    });

    it("should handle pagination correctly", async () => {
      const mockWorkflows = [mockWorkflow, { ...mockWorkflow, id: "456" }];
      const mockResponse = createMockResponse(mockWorkflows);
      apiHandler.get.mockResolvedValue(mockResponse);

      const result = await service.list({ page: 0, per_page: 2 });

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/workflows", {
        page: 0,
        per_page: 2,
      });
      expect(result).toEqual([
        {
          ...omitKeys(mockWorkflows[0], ["date"]),
          created_date: mockWorkflows[0].date,
        },
        {
          ...omitKeys(mockWorkflows[1], ["date"]),
          created_date: mockWorkflows[1].date,
        },
      ]);
    });

    it("should handle API errors", async () => {
      const error = new ApiError("Failed to fetch workflows");
      apiHandler.get.mockRejectedValue(error);
      await expect(service.list()).rejects.toThrow(error);
    });
  });

  describe("get", () => {
    it("should get workflow by ID", async () => {
      apiHandler.get.mockResolvedValue(mockWorkflow);

      const result = await service.get("123");

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/workflows/id/123");
      expect(result).toEqual({
        ...omitKeys(mockWorkflow, ["date"]),
        created_date: mockWorkflow.date,
      });
    });

    it("should handle not found error", async () => {
      const error = new NotFoundError("Workflow", "non-existent");
      apiHandler.get.mockRejectedValue(error);
      await expect(service.get("non-existent")).rejects.toThrow(error);
    });

    it("should handle API errors", async () => {
      const error = new ApiError("Failed to fetch workflow");
      apiHandler.get.mockRejectedValue(error);
      await expect(service.get("123")).rejects.toThrow(error);
    });
  });

  describe("delete", () => {
    it("should delete workflow by ID", async () => {
      const mockResponse = { success: true };
      apiHandler.delete.mockResolvedValue(mockResponse);

      const result = await service.delete("123");

      expect(apiHandler.delete).toHaveBeenCalledWith("/v1/workflows/123");
      expect(result).toEqual(mockResponse);
    });

    it("should handle not found error", async () => {
      const error = new NotFoundError("Workflow", "non-existent");
      apiHandler.delete.mockRejectedValue(error);
      await expect(service.delete("non-existent")).rejects.toThrow(error);
    });

    it("should handle API errors", async () => {
      const error = new ApiError("Deletion failed");
      apiHandler.delete.mockRejectedValue(error);
      await expect(service.delete("123")).rejects.toThrow(error);
    });
  });

  describe("run", () => {
    const mockResponse = { execution_id: "456", success: true };
    const workflowId = "123";
    const userInput = "test input";

    it("should run workflow with input", async () => {
      const executionService = new WorkflowExecutionService(apiHandler, workflowId);
      jest.spyOn(service, "executions").mockReturnValue(executionService);
      apiHandler.post.mockResolvedValue(mockResponse);

      const result = await service.run(workflowId, userInput);

      expect(apiHandler.post).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions`,
        {
          user_input: userInput,
          file_name: undefined,
          propagate_headers: undefined,
        },
        {},
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should run workflow without input", async () => {
      const executionService = new WorkflowExecutionService(apiHandler, workflowId);
      jest.spyOn(service, "executions").mockReturnValue(executionService);
      apiHandler.post.mockResolvedValue(mockResponse);

      const result = await service.run(workflowId);

      expect(apiHandler.post).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions`,
        {
          user_input: undefined,
          file_name: undefined,
          propagate_headers: undefined,
        },
        {},
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should run workflow with tags and forward them to create", async () => {
      const executionService = new WorkflowExecutionService(apiHandler, workflowId);
      jest.spyOn(service, "executions").mockReturnValue(executionService);
      apiHandler.post.mockResolvedValue(mockResponse);

      const tags = ["experiment", "sdk-test"];
      const result = await service.run(
        workflowId,
        userInput,
        undefined,
        undefined,
        undefined,
        undefined,
        tags,
      );

      expect(apiHandler.post).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions`,
        {
          user_input: userInput,
          file_name: undefined,
          propagate_headers: undefined,
          tags,
        },
        {},
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should handle API errors during execution", async () => {
      const executionService = new WorkflowExecutionService(apiHandler, workflowId);
      jest.spyOn(service, "executions").mockReturnValue(executionService);

      const error = new ApiError("Execution failed");
      apiHandler.post.mockRejectedValue(error);

      await expect(service.run(workflowId, userInput)).rejects.toThrow(error);
    });
  });

  describe("executions", () => {
    it("should return workflow execution service instance", () => {
      const workflowId = "123";
      const executionService = service.executions(workflowId);

      expect(executionService).toBeInstanceOf(WorkflowExecutionService);
      expect((executionService as any).workflowId).toBe(workflowId);
    });
  });

  describe("typed contract results", () => {
    const params: WorkflowCreateParams = {
      project: "p",
      name: "n",
      yaml_config: "states: []",
      mode: WorkflowMode.SEQUENTIAL as WorkflowModeType,
      shared: false,
    };
    const issue = {
      id: "i1",
      message: "bad",
      path: "a.b",
      state_id: "s1",
      config_line: 3,
      outcome: "ERROR",
      meta: { label: "L", strict_source: "x" },
      kind: "k",
    };
    const coverage = {
      validated_states: 1,
      total_states: 2,
      uncovered_state_ids: ["s2"],
      analysed: true,
      cap_reached: false,
    };
    const contractBody = {
      error: {
        message: "outer",
        details: {
          error_type: "contract_validation",
          message: "Contract validation failed",
          errors: [issue],
          warnings: [{ id: "w1", message: "warn" }],
          coverage,
          warnings_truncated: 2,
        },
      },
    };
    const apiError = (status: number, body: unknown, message = "orig") =>
      new ApiError(message, status, undefined, undefined, body);
    const json = { params: { error_format: "json" } };

    it("create without typedErrors sends no config", async () => {
      apiHandler.post.mockResolvedValue({ message: "ok" });
      await service.create(params);
      expect(apiHandler.post).toHaveBeenCalledWith("/v1/workflows", params);
    });

    it("create with typedErrors sends error_format and maps result", async () => {
      apiHandler.post.mockResolvedValue({ message: "ok", coverage, warnings: [issue] });
      const result = await service.create(params, { typedErrors: true });
      expect(apiHandler.post).toHaveBeenCalledWith("/v1/workflows", params, json);
      expect(result.warnings).toEqual([issue]);
      expect(result.coverage).toEqual(coverage);
      expect(result.warnings_truncated).toBe(0);
    });

    it("update with typedErrors sends error_format", async () => {
      apiHandler.put.mockResolvedValue({ message: "ok" });
      await service.update("9", params, { typedErrors: true });
      expect(apiHandler.put).toHaveBeenCalledWith("/v1/workflows/9", params, json);
    });

    it("throws WorkflowValidationError on contract 400 (opt-in)", async () => {
      apiHandler.post.mockRejectedValue(apiError(400, contractBody));
      const err = await service.create(params, { typedErrors: true }).catch((e) => e);
      expect(err).toBeInstanceOf(WorkflowValidationError);
      expect(err).toBeInstanceOf(ApiError);
      expect(err.statusCode).toBe(400);
      expect(err.message).toBe("Contract validation failed");
      expect(err.errors).toEqual([issue]);
      expect(err.warnings).toEqual([{ id: "w1", message: "warn" }]);
      expect(err.coverage).toEqual(coverage);
      expect(err.warningsTruncated).toBe(2);
    });

    it("typed error without warnings_truncated exposes 0", async () => {
      const { warnings_truncated: _omit, ...details } = contractBody.error.details;
      apiHandler.post.mockRejectedValue(apiError(400, { error: { details } }));
      const err = await service.create(params, { typedErrors: true }).catch((e) => e);
      expect(err.warningsTruncated).toBe(0);
    });

    it("save result passes warnings_truncated count through", async () => {
      apiHandler.post.mockResolvedValue({ message: "ok", warnings_truncated: 2 });
      const result = await service.create(params, { typedErrors: true });
      expect(result.warnings_truncated).toBe(2);
    });

    it("does not convert contract 400 without typedErrors", async () => {
      const original = apiError(400, contractBody);
      apiHandler.post.mockRejectedValue(original);
      await expect(service.create(params)).rejects.toBe(original);
    });

    it("dryRun accepts null name and description", async () => {
      apiHandler.post.mockResolvedValueOnce({ message: "valid" });
      await service.dryRun({ yaml_config: "x: 1", project: "p", name: null, description: null });
      expect(apiHandler.post).toHaveBeenCalledWith(
        "/v1/workflows/validate",
        { yaml_config: "x: 1", project: "p", name: null, description: null },
        json,
      );
    });

    it("keeps integration warning fields on save and dry-run", async () => {
      const slot = { kind: "consumer_slot", assistant_ref: "a1", tool_name: "t", credential_type: "Jira" };
      const owner = {
        kind: "tool_access_owner_integration",
        message: "m",
        step_id: "s1",
        tool_name: "t",
        integration_alias: "alias",
      };
      apiHandler.post.mockResolvedValueOnce({ data: { id: "w1" }, warnings: [slot, owner] });
      const saved = await service.create(params);
      expect(saved.warnings[0].assistant_ref).toBe("a1");
      expect(saved.warnings[0].credential_type).toBe("Jira");
      expect(saved.warnings[1].step_id).toBe("s1");
      expect(saved.warnings[1].integration_alias).toBe("alias");

      apiHandler.post.mockResolvedValueOnce({ warnings: [slot, owner] });
      const checked = await service.dryRun({ yaml_config: "x: 1", project: "p" });
      expect(checked.warnings).toEqual([slot, owner]);
    });

    it("dryRun posts to validate with error_format and throws typed error", async () => {
      apiHandler.post.mockResolvedValueOnce({ message: "valid", warnings: [issue], warnings_truncated: 2 });
      const ok = await service.dryRun({ yaml_config: "x: 1", project: "p", mode: "Sequential", name: "n" });
      expect(apiHandler.post).toHaveBeenCalledWith(
        "/v1/workflows/validate",
        { yaml_config: "x: 1", project: "p", mode: "Sequential", name: "n" },
        json,
      );
      expect(ok.warnings).toEqual([issue]);
      expect(ok.warnings_truncated).toBe(2);

      apiHandler.post.mockRejectedValueOnce(apiError(400, contractBody));
      await expect(service.dryRun({ yaml_config: "x", project: "p" })).rejects.toBeInstanceOf(
        WorkflowValidationError,
      );
    });

    it.each([
      ["non-contract 400", apiError(400, { error: { details: { error_type: "other" } } })],
      ["422", apiError(422, contractBody)],
      ["404", new NotFoundError("Resource", "/v1/workflows/validate", { body: contractBody })],
      ["string body", apiError(400, "<html>bad</html>")],
      ["null body", apiError(400, null)],
      ["malformed details", apiError(400, { error: { details: { error_type: "contract_validation" } } })],
    ])("rethrows %s untouched", async (_name, original) => {
      apiHandler.post.mockRejectedValue(original);
      await expect(service.create(params, { typedErrors: true })).rejects.toBe(original);
      await expect(service.dryRun({ yaml_config: "x", project: "p" })).rejects.toBe(original);
    });

    it("round-trips the four workflow keys through create, update and read", async () => {
      const yaml_config = [
        "input_schema:",
        "  type: object",
        "save_validation: strict",
        "require_input_contracts: true",
        "runtime_validation: warn",
      ].join("\n");
      const keys = ["input_schema", "save_validation", "require_input_contracts", "runtime_validation"];
      apiHandler.post.mockResolvedValue({ message: "ok" });
      apiHandler.put.mockResolvedValue({ message: "ok" });
      apiHandler.get.mockResolvedValue({ ...mockWorkflow, yaml_config });
      await service.create({ ...params, yaml_config });
      await service.update("123", { ...params, yaml_config });
      const read = await service.get("123");
      const sent = [
        (apiHandler.post.mock.calls[0][1] as { yaml_config: string }).yaml_config,
        (apiHandler.put.mock.calls[0][1] as { yaml_config: string }).yaml_config,
        read.yaml_config,
      ];
      for (const text of sent) {
        expect(text).toBe(yaml_config);
        for (const key of keys) expect(text).toContain(key);
      }
    });

    it("round-trips the four workflow keys inside yaml_config", async () => {
      const yaml_config = [
        "input_schema:",
        "  type: object",
        "save_validation: strict",
        "require_input_contracts: true",
        "runtime_validation: warn # depends on an unmerged backend branch",
      ].join("\n");
      apiHandler.post.mockResolvedValue({ message: "ok" });
      await service.create({ ...params, yaml_config });
      expect(apiHandler.post).toHaveBeenCalledWith(
        "/v1/workflows",
        expect.objectContaining({ yaml_config }),
      );
      for (const key of ["input_schema", "save_validation", "require_input_contracts", "runtime_validation"]) {
        expect((apiHandler.post.mock.calls[0][1] as { yaml_config: string }).yaml_config).toContain(key);
      }
    });
  });
});
