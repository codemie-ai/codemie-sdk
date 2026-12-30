import type {
  Workflow,
  WorkflowFinding,
  WorkflowSaveResult,
  WorkflowExecution,
  WorkflowExecutionResponse,
  WorkflowResponse,
} from "../models";
import { groupFindingsByState } from "../models/workflow";
import { omitUndefined } from "../utils/helpers";

export class WorkflowMapper {
  static mapWorkflowResponse(response: WorkflowResponse): Workflow {
    return omitUndefined({
      id: response.id,
      project: response.project,
      name: response.name,
      description: response.description,
      yaml_config: response.yaml_config,
      mode: response.mode,
      shared: response.shared,
      icon_url: response.icon_url,
      created_date: response.date,
      update_date: response.update_date,
      created_by: response.created_by,
      headroom_config: response.headroom_config,
    });
  }

  static mapWorkflowExecutionResponse(response: WorkflowExecutionResponse): WorkflowExecution {
    return omitUndefined({
      id: response.id,
      execution_id: response.execution_id,
      workflow_id: response.workflow_id,
      overall_status: response.overall_status,
      created_date: response.date,
      prompt: response.prompt,
      updated_date: response.updated_date,
      created_by: response.created_by,
      tokens_usage: response.tokens_usage,
      // Findings depend on an unmerged backend branch; older bodies omit them.
      findings: response.findings ?? [],
      // Absent means the check was off or the read failed; keep it unknown.
      findings_total: response.findings_total,
      dropped_count: response.dropped_count,
      // Single get and list items; null stays null, an absent field emits no key.
      recovery: response.recovery,
    });
  }

  /** Map a save response body; unknown keys and vocabulary strings are kept. */
  static mapSaveResult(body: Record<string, unknown>): WorkflowSaveResult {
    return {
      ...body,
      warnings: (body.warnings as WorkflowSaveResult["warnings"] | undefined) ?? [],
      warnings_truncated: (body.warnings_truncated as number | undefined) ?? 0,
    };
  }

  /** Group findings by state_id; see groupFindingsByState. */
  static findingsByState(findings: readonly WorkflowFinding[] | null | undefined): Record<string, WorkflowFinding[]> {
    return groupFindingsByState(findings);
  }
}
