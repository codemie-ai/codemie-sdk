import { z } from "zod";
import { WorkflowMode } from "../models/workflow";

/**
 * Workflow list parameters schema
 */
export const WorkflowListParamsSchema = z
  .object({
    page: z.number().default(0),
    per_page: z.number().default(10),
    projects: z.array(z.string()).optional(),
    search: z.string().optional(),
  })
  .readonly();
export type WorkflowListParams = Partial<z.infer<typeof WorkflowListParamsSchema>>;

/**
 * Workflow create parameters schema
 */
export const WorkflowCreateParamsSchema = z
  .object({
    project: z.string(),
    name: z.string(),
    description: z.string().optional(),
    yaml_config: z.string(),
    mode: z.enum([WorkflowMode.SEQUENTIAL, WorkflowMode.AUTONOMOUS]),
    shared: z.boolean(),
    icon_url: z.string().optional(),
  })
  .readonly();
export type WorkflowCreateParams = z.infer<typeof WorkflowCreateParamsSchema>;

/**
 * Workflow update parameters schema
 */
export const WorkflowUpdateParamsSchema = z
  .object({
    project: z.string(),
    name: z.string(),
    description: z.string().optional(),
    yaml_config: z.string(),
    mode: z.enum([WorkflowMode.SEQUENTIAL, WorkflowMode.AUTONOMOUS]).optional(),
    shared: z.boolean().optional(),
    icon_url: z.string().optional(),
  })
  .readonly();
export type WorkflowUpdateParams = z.infer<typeof WorkflowUpdateParamsSchema>;

/**
 * Workflow evaluation parameters schema
 */
export const WorkflowEvaluationParamsSchema = z
  .object({
    dataset_id: z.string(),
    experiment_name: z.string(),
    max_concurrency: z.number().min(1).max(5).default(1),
  })
  .readonly();
export type WorkflowEvaluationParams = z.infer<typeof WorkflowEvaluationParamsSchema>;

/**
 * Workflow execution list parameters schema
 */
export const WorkflowExecutionListParamsSchema = z
  .object({
    page: z.number().default(0),
    per_page: z.number().default(10),
  })
  .readonly();
export type WorkflowExecutionListParams = Partial<
  z.infer<typeof WorkflowExecutionListParamsSchema>
>;

/**
 * Workflow execution create parameters schema
 */
export const WorkflowExecutionCreateParamsSchema = z
  .object({
    user_input: z
      .union([
        z.string(),
        z.record(z.string(), z.unknown()),
        z.array(z.unknown()),
        z.number(),
        z.boolean(),
      ])
      .optional(),
    file_name: z.string().optional(),
    session_id: z.string().optional(),
    propagate_headers: z.boolean().optional(),
    tags: z.array(z.string()).optional(),
    disable_cache: z.boolean().optional(),
  })
  .readonly();
export type WorkflowExecutionCreateParams = z.infer<typeof WorkflowExecutionCreateParamsSchema>;

/**
 * Workflow execution state list parameters schema
 */
export const WorkflowExecutionStateListParamsSchema = z
  .object({
    page: z.number().default(0),
    per_page: z.number().default(10),
  })
  .readonly();
export type WorkflowExecutionStateListParams = Partial<
  z.infer<typeof WorkflowExecutionStateListParamsSchema>
>;

/**
 * Options for create and update. With `typedErrors` the request carries
 * error_format=json and a contract validation failure throws ContractValidationError.
 */
export interface WorkflowSaveOptions {
  typedErrors?: boolean;
}

/**
 * Workflow dry-run parameters schema. Nothing is saved.
 */
export const WorkflowDryRunParamsSchema = z
  .object({
    yaml_config: z.string(),
    project: z.string(),
    mode: z.enum([WorkflowMode.SEQUENTIAL, WorkflowMode.AUTONOMOUS]).optional(),
    name: z.string().nullish(),
    description: z.string().nullish(),
  })
  .readonly();
export type WorkflowDryRunParams = z.infer<typeof WorkflowDryRunParamsSchema>;
