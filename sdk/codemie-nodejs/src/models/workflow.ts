/** Models for workflow functionality */
import type { BaseUser, TokensUsage } from "./common";
import type { HeadroomOverride } from "./headroom";

/** Available workflow modes */
export const WorkflowMode = {
  SEQUENTIAL: "Sequential",
  AUTONOMOUS: "Autonomous",
} as const;
export type WorkflowModeType = (typeof WorkflowMode)[keyof typeof WorkflowMode];

/** Workflow execution status */
export const ExecutionStatus = {
  IN_PROGRESS: "In Progress",
  NOT_STARTED: "Not Started",
  INTERRUPTED: "Interrupted",
  FAILED: "Failed",
  SUCCEEDED: "Succeeded",
  ABORTED: "Aborted",
  RECOVERING: "RECOVERING",
  NEEDS_TRIAGE: "NEEDS_TRIAGE",
  AUTHENTICATION_REQUIRED: "AUTHENTICATION_REQUIRED",
} as const;
export type ExecutionStatusType = (typeof ExecutionStatus)[keyof typeof ExecutionStatus];

/** Workflow API response */
export interface WorkflowResponse {
  /** Unique identifier */
  id: string;
  /** Project name */
  project: string;
  /** Workflow name */
  name: string;
  /** Workflow description */
  description?: string;
  /** YAML configuration */
  yaml_config?: string;
  /** Workflow execution mode */
  mode: WorkflowModeType;
  /** Whether workflow is shared */
  shared: boolean;
  /** URL to workflow icon */
  icon_url?: string;
  /** Creation date */
  date: string;
  /** Last update date */
  update_date: string;
  /** Creator information */
  created_by: BaseUser;
  /** Headroom settings from the workflow YAML (detail endpoint) */
  headroom_config?: HeadroomOverride;
}

/** Workflow model */
export interface Workflow {
  /** Unique identifier */
  id: string;
  /** Project name */
  project: string;
  /** Workflow name */
  name: string;
  /** Workflow description */
  description?: string;
  /** YAML configuration */
  yaml_config?: string;
  /** Workflow execution mode */
  mode: WorkflowModeType;
  /** Whether workflow is shared */
  shared: boolean;
  /** URL to workflow icon */
  icon_url?: string;
  /** Creation date */
  created_date: string;
  /** Last update date */
  update_date: string;
  /** Creator information */
  created_by: BaseUser;
  /** Project display name, populated at response time */
  display_name?: string | null;
  /** Headroom settings from the workflow YAML (detail endpoint) */
  headroom_config?: HeadroomOverride;
}

/** Workflow execution API response */
export interface WorkflowExecutionResponse {
  /** Unique identifier */
  id: string;
  /** Execution identifier */
  execution_id: string;
  /** Associated workflow identifier */
  workflow_id: string;
  /** Execution status */
  overall_status: ExecutionStatusType;
  /** Creation date */
  date: string;
  /** Execution prompt */
  prompt: string;
  /** Last update date */
  updated_date?: string;
  /** Creator information */
  created_by: BaseUser;
  /** Token usage statistics */
  tokens_usage?: TokensUsage;
}

/** Model representing a workflow execution */
export interface WorkflowExecution {
  /** Unique identifier */
  id: string;
  /** Execution identifier */
  execution_id: string;
  /** Associated workflow identifier */
  workflow_id: string;
  /** Execution status */
  overall_status: ExecutionStatusType;
  /** Creation date */
  created_date: string;
  /** Execution prompt */
  prompt: string;
  /** Last update date */
  updated_date?: string;
  /** Creator information */
  created_by: BaseUser;
  /** Token usage statistics */
  tokens_usage?: TokensUsage;
}

/** Model for workflow execution state thought */
export interface WorkflowExecutionStateThought {
  /** Unique identifier */
  id: string;
  /** Thought content */
  text: string;
  /** Creation timestamp */
  created_at: string;
  /** Parent thought identifier */
  parent_id?: string;
}

/** Model for workflow execution state */
export interface WorkflowExecutionState {
  /** Unique identifier */
  id: string;
  /** Execution identifier */
  execution_id: string;
  /** State name */
  name: string;
  /** Associated task */
  task?: string;
  /** State status */
  status: ExecutionStatusType;
  /** Start timestamp */
  started_at?: string;
  /** Completion timestamp */
  completed_at?: string;
}

/** Model for workflow execution state output */
export interface WorkflowExecutionStateOutput {
  /** Output content */
  output?: string;
}
