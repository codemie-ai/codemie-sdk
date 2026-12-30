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

/** Contract issue outcomes. The field is an open string; unknown values pass through. */
export const OUTCOME_ERROR = "ERROR";
export const OUTCOME_WARNING = "WARNING";
export const OUTCOME_UNVERIFIED = "UNVERIFIED";

/** Known values of other open-string vocabularies; unknown values still pass through. */
export const KIND_CONTRACT_VALIDATION = "contract_validation";
export const STRICT_SOURCE_WORKFLOW = "workflow";
export const STRICT_SOURCE_STATE = "state";
export const MODE_WARN = "warn";
export const MODE_STRICT = "strict";

/** Display metadata for a contract issue */
export interface ContractIssueMeta {
  label?: string | null;
  /** Open string */
  strict_source?: string | null;
}

/** One contract validation finding */
export interface ContractIssue {
  id?: string | null;
  message?: string | null;
  path?: string | null;
  details?: unknown;
  state_id?: string | null;
  config_line?: number | null;
  config_path?: string | null;
  config_section?: string | null;
  /** Open string; see OUTCOME_* constants */
  outcome?: string | null;
  meta?: ContractIssueMeta | null;
  /** Open string */
  kind?: string | null;
  /** Integration warnings (`consumer_slot`, `tool_access_owner_integration`) */
  assistant_ref?: string | null;
  tool_name?: string | null;
  credential_type?: string | null;
  step_id?: string | null;
  integration_alias?: string | null;
}

/** How much of the workflow the contract validation covered */
export interface ContractCoverage {
  validated_states: number;
  total_states: number;
  uncovered_state_ids: string[];
  analysed?: boolean | null;
  cap_reached?: boolean | null;
}

/** Result of creating or updating a workflow. Raw response keys are kept. */
export interface WorkflowSaveResult {
  /** The saved workflow when the backend wraps it */
  data?: { id?: string; [key: string]: unknown };
  /** The saved workflow's ID when the backend sends the workflow flat */
  id?: string;
  message?: string | null;
  warnings: ContractIssue[];
  coverage?: ContractCoverage | null;
  /** Number of warnings omitted by the backend cap; 0 when none */
  warnings_truncated: number;
  [key: string]: unknown;
}

/**
 * One runtime finding recorded for a workflow execution. `check` and `mode`
 * are open strings. Depends on an unmerged backend branch; until it ships,
 * executions carry no findings.
 */
export interface WorkflowFinding {
  id?: string | null;
  execution_state_id?: string | null;
  state_id?: string | null;
  iteration_key?: string | null;
  check?: string | null;
  field?: string | null;
  expected?: unknown;
  actual?: unknown;
  mode?: string | null;
  message?: string | null;
  provenance?: Record<string, unknown> | null;
  date?: string | null;
}

/** Group findings by state_id; findings without one are skipped. A missing list gives `{}`. */
export function groupFindingsByState(
  findings: readonly WorkflowFinding[] | null | undefined,
): Record<string, WorkflowFinding[]> {
  const grouped = Object.create(null) as Record<string, WorkflowFinding[]>;
  if (!findings) return grouped;
  for (const finding of findings) {
    if (!finding.state_id) continue;
    const bucket = grouped[finding.state_id] ?? [];
    bucket.push(finding);
    grouped[finding.state_id] = bucket;
  }
  return grouped;
}

/** Recovery details of an execution; filled for NEEDS_TRIAGE and RECOVERING, on a single get and on list items; Redis-only fields can be null on list items */
export interface RecoveryView {
  /** Why the execution was interrupted */
  reason?: string | null;
  /** Step that was interrupted */
  interrupted_step?: string | null;
  /** Recovery attempt number */
  attempt?: number | null;
  /** Last checkpoint time (ISO date-time string) */
  last_checkpoint_at?: string | null;
  /** Computed time of the next attempt (ISO date-time string) */
  computed_next_attempt_at?: string | null;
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
  /** Runtime findings for this execution; absent on older backends */
  findings?: WorkflowFinding[];
  /** Total findings recorded, including dropped ones */
  findings_total?: number;
  /** Findings recorded but not returned */
  dropped_count?: number;
  /** Recovery details; null for other statuses, absent on older backends */
  recovery?: RecoveryView | null;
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
  /** Runtime findings for this execution (empty on older backends) */
  findings?: WorkflowFinding[];
  /** Total findings recorded, including dropped ones */
  findings_total?: number;
  /** Findings recorded but not returned */
  dropped_count?: number;
  /** Recovery details; null for other statuses, absent on older backends */
  recovery?: RecoveryView | null;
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
