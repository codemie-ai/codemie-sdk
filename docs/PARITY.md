# SDK Parity Guide

## The rule

The Python SDK (`sdk/codemie-python`) and the Node.js SDK (`sdk/codemie-nodejs`) expose the same CodeMie API. When you add or change a service or method in one SDK, make the matching change in the other in the same PR, or record the gap in the table below and say why in the PR description.

## Naming

- Node method and function names are the camelCase form of the Python snake_case name: `get_project_detail` is `getProjectDetail`.
- Payload and query keys stay snake_case in both SDKs (`is_project_admin`, `per_page`), because they are wire names.
- Argument order follows the Python signature. Note that `UserService` project methods take `(userId, projectName)`, while the same-named `ProjectService` methods take `(projectName, userId)`.

## Known behavioural differences

| Area | Python | Node.js |
|------|--------|---------|
| Response envelope | `wrap_response` unwraps the `data` field per call. | Each call unwraps `data` itself (falling back to the body when absent). A few endpoints return a raw body with no envelope (`listProjects`, `transferOwnership`) and are returned as is. |
| 404 | `requests.exceptions.HTTPError` with status 404. | `NotFoundError`. |
| Path segments | Not URL-encoded by the SDK. | Encoded with `encodeURIComponent`. |
| Bulk remove / assign limits | No client-side cap on `bulk_remove_users_from_project`. | `bulkRemoveUsersFromProject` accepts 1 to 100 ids and `bulkAssignUsersToProject` 1 to 1000 users; anything else throws a zod error before the request. This cap is the Node contract. Python should adopt the same cap, or the backend should enforce it, to close the divergence. |
| `project_exists` | Returns `False` only on a 404, re-raises other errors. | `projectExists` does the same with `NotFoundError`. |
| Integration credential enums | `<Type>Keys` and `<Type><KeyName>Options` enums, `KEY_ENUMS` and `OPTION_ENUMS` list the credential keys and select options per integration type. | Not available yet; keys are plain strings. A follow-up change adds them. |
| Secret keys and resource references | `SECRET_KEYS`, `is_secret_key` and `RESOURCE_KEYS` say which credential keys are secret and which hold another resource's id. | Not available yet. A follow-up change adds them. |
| Chat datasource override | `AssistantChatRequest.context_override` is sent as `contextOverride` on the assistant chat calls. `AssistantService.get_context` takes `completed_only`. | `AssistantChatParams` has no matching field, so the override cannot be set from the Node.js SDK yet. |
| Hosted application errors | Failures raise `HostedAppError`, a subclass of both `ApiError` and `requests.HTTPError`; `response` is the `requests.Response`, attributes are snake_case (`idempotency_key`, `if_match`, `retry_after`, `upload_handle`). A change that gets no answer (a dropped connection, a timeout) re-raises the `requests` exception with `idempotency_key` and `if_match` set on it. | Failures extend `ApiError` (not-found kinds extend `NotFoundError`, and `instanceof HostedAppError` matches them too); the properties are camelCase (`idempotencyKey`, `ifMatch`, `retryAfter`, `uploadHandle`). A change that gets no answer is a `HostedAppError` with status 500 that carries the key and If-Match. |
| Hosted download stream | `download_original` returns an object with `iter_content(chunk_size)`, `close()` and `with` support over a `requests` stream; `timeout` is a `(connect, read)` tuple. | `downloadOriginal` returns a Node `Readable` plus metadata; the idle timeout destroys the stream. |
| Hosted argument shape | Positional and keyword parameters per method, with optional `if_match` and `idempotency_key`. | Path ids, then one snake_case request object, then `options?: { if_match?, idempotency_key? }`. |
| Hosted unknown input keys | `list_applications` forwards extra `**filters` to the server as they are, so a misspelled filter returns an unfiltered list. | The hosted input schemas (list, create, update, version start, version list) are strict: an unknown key raises `InvalidRequestError` before the request. |
| xWiki datasources | `XWikiDataSourceRequest` and `UpdateXWikiDataSourceRequest` create and update xWiki knowledge bases, including `embedding_model`. | No xWiki datasource type, so xWiki knowledge bases cannot be created or updated from the Node.js SDK. Adding the type is a separate change. |
| Direct tool invocation | `ToolService.invoke(tool_name, request)` (`client.tools`) posts to `/v1/tools/{tool_name}/invoke`. Python only for now. | Not available yet; there is no `client.tools`. A follow-up change adds it. |

## Services and methods

"Both" lists methods present on both sides under the naming rule (shown in Node form). "Python only" lists the Python names missing in Node. "Node only" lists Node methods with no same-named Python method (mostly renamed, for example `createProvider` versus `create_provider_datasource`). A row with `(gap)` has no Node module at all.

New in this change: `project_exists` / `projectExists` (both SDKs), the whole Node `ProjectService` (`client.projects`) the admin methods of the Node `UserService`, and the later Python additions `update_allowed_models`, `reset_allowed_models`, `list_projects(cost_center_ids)`, `list_projects(budget_category)` (Python only for now; Node `listProjects` does not take the filter yet), `remap_user` and `get_admin_user_conversation`.

| Python module | Node module | Both | Python only | Node only |
|---------------|-------------|------|-------------|-----------|
| `a2a` | - (gap) | - | `get_agent_card` | - |
| `activity_event` | - (gap) | - | `list_events`, `get_filter_options` | - |
| `admin` | - (gap) | - | `list_applications`, `create_application`, `create_local_user`, `list_users`, `delete_user`, `list_llm_model_statuses`, `set_llm_model_status`, `bulk_set_llm_model_statuses`, `get_global_default_llm_model`, `set_global_default_llm_model`, `reset_global_default_llm_model` | - |
| `analytics` | `analytics` | `getSummaries`, `getCliSummary`, `getUsers`, `getAssistantsChats`, `getWorkflows`, `getToolsUsage`, `getWebhooksInvocation`, `getMcpServers`, `getMcpServersByUsers`, `getProjectsSpending`, `getLlmsUsage`, `getUsersSpending`, `getBudgetSoftLimit`, `getBudgetHardLimit`, `getUsersActivity`, `getProjectsActivity`, `getAgentsUsage`, `getCliAgents`, `getCliLlms`, `getCliUsers`, `getCliErrors`, `getCliRepositories` | `get_assistants_requests`, `get_workflows_executions`, `get_attributes_usage`, `get_budget_usage`, `get_user_project_spending`, `get_cli_insights_user_detail`, `get_leaderboard_summary`, `get_leaderboard_scores`, `get_leaderboard_tiers`, `get_leaderboard_top_performers`, `get_leaderboard_dimensions`, `get_leaderboard_entries`, `get_leaderboard_seasons`, `get_leaderboard_projects`, `get_leaderboard_framework`, `send_cli_hook_events`, `get_cli_sessions`, `ingest_cli_analytics_event_hooks`, `ingest_cli_analytics_logs`, `get_cli_analytics_cost`, `get_cli_analytics_users`, `get_cli_analytics_sessions`, `get_cli_analytics_session`, `get_cli_analytics_repositories`, `get_hosted_application_usage`, `get_hosted_applications_usage`, `get_routing_summary`, `get_llms_expenses`, `get_platform_spending_by_users`, `get_cli_spending_by_users`, `get_project_member_spending`, `get_power_users`, `get_top_agents_usage`, `get_top_workflow_usage`, `get_published_to_marketplace`, `get_routing_requested_model_distribution`, `get_routing_activity`, `get_routing_paths` | - |
| `assistant` | `assistant` | `list`, `get`, `getBySlug`, `create`, `update`, `getTools`, `delete`, `getPrebuilt`, `getPrebuiltBySlug`, `listVersions`, `getVersion`, `chat`, `chatBySlug`, `askVirtual`, `compareVersions`, `rollbackToVersion`, `chatWithVersion`, `evaluate`, `getConversationMetrics` | `get_context`, `get_builtin_subagents`, `upload_file_to_chat`, `export`, `publish`, `unpublish`, `marketplace_validate`, `generate`, `generate_prompt`, `refine`, `resume_tool_call`, `react`, `remove_reactions`, `list_project_mapping`, `enable_for_project`, `disable_for_project`, `get_user_mapping`, `save_user_mapping`, `delete_user_mapping`, `list_shared_with`, `share`, `revoke_share`, `search_sharable_users` | `listPaginated` |
| `budgets` | - (gap) | - | `delete` | - |
| `categories` | `category` | `getCategories`, `listCategories`, `getCategory`, `createCategory`, `updateCategory`, `deleteCategory` | - | - |
| `codemie_guardrails` | - (gap) | - | `assign_guardrails` | - |
| `conversation` | `conversation` | `list`, `listByAssistantId`, `create`, `delete` | `get_conversation`, `chat`, `update`, `delete_all`, `get_files`, `list_folders`, `create_folder`, `update_folder`, `delete_folder`, `upsert_history`, `delete_history`, `delete_history_by_index`, `update_history_by_index`, `share_conversation`, `get_shared_conversation`, `create_feedback`, `delete_feedback`, `finish`, `finish_bulk`, `list_admin` | `get` |
| `cost_center` | - (gap) | - | `create_cost_center`, `delete_cost_center`, `list_cost_centers`, `get_budget_rollup`, `get_project_budgets` | - |
| `customer_config_service` | - (gap) | - | `list_declarations`, `get_config`, `is_mcp_custom_servers_disabled`, `save_setting`, `reset_setting` | - |
| `datasource` | `datasource` | `create`, `update`, `list`, `get`, `delete`, `getAssistantsUsingDatasource`, `getElasticsearchStats` | `create_file_datasource`, `create_provider_datasource`, `update_provider_datasource`, `health_check`, `get_jira_fields` | `createProvider` |
| `dynamic_config` | - (gap) | - | `set`, `delete` | - |
| `export` | - (gap) | - | `export`, `export_raw` | - |
| `files` | `files` | `bulkUpload`, `getFile` | - | `upload` |
| `hosted_application` | `hosted_application` (`client.hostedApplications`) | `capabilities`, `listApplications`, `getApplication`, `createApplication`, `updateApplication`, `deleteApplication`, `startVersion`, `uploadArtifact`, `completeVersion`, `getVersion`, `listVersions`, `getVersionValidation`, `configureVersion`, `activate`, `cancelVersion`, `retryVersion`, `resetUpload`, `uploadVersion`, `waitForValidation`, `downloadOriginal` | `with_token`, `usage`, `get_thumbnail`, `upload_cover`, `remove_cover`, `deletion_status`, `select_version`, `marketplace_publish`, `marketplace_unpublish`, `share_with_users`, `unshare`, `shared_with`, `sharable_users`, `get_share_link`, `create_share_link`, `delete_share_link`, `open_share_link`, `launch`, `suspend_application`, `reinstate_application` | - |
| `integration` | `integration` | `list`, `get`, `getByAlias`, `create`, `update`, `delete` | `list_available`, `list_combined`, `test`, `transfer` | - |
| `llm` | `llm` | `list`, `listEmbeddings` | `list_for_project` | - |
| `marketplace_management` | - (gap) | - | `get_overview`, `list_pending`, `list_marketplace_assistants`, `list_cleanup`, `start_audit`, `get_audit_status`, `get_detail`, `approve`, `reject`, `force_publish`, `withdraw` | - |
| `mcp_configs` | - (gap) | - | `create`, `get`, `list`, `clone`, `update`, `delete` | - |
| `mermaid` | - (gap) | - | `generate_diagram` | - |
| `project` | `project` | `createProject`, `listProjects`, `getProjectDetail`, `updateProject`, `deleteProject`, `transferOwnership`, `assignUserToProject`, `updateUserProjectAssignment`, `removeUserFromProject`, `bulkAssignUsersToProject`, `bulkRemoveUsersFromProject`, `validateUsersFromCsv`, `importUsersFromCsv`, `projectExists`, `updateAllowedModels`, `resetAllowedModels` | `set_user_model_override`, `get_user_model_override`, `list_user_model_overrides`, `delete_user_model_override`, `batch_user_model_overrides` | - |
| `project_budget_groups` | - (gap) | - | `list_by_project`, `get`, `update`, `create`, `delete` | - |
| `provisioning` | - (gap) | - | `with_token`, `list_projects`, `set_budget`, `adjust_budget`, `cancel_budget` | - |
| `skill` | `skill` | `list`, `get`, `create`, `update`, `delete`, `importSkill`, `export`, `attachToAssistant`, `detachFromAssistant`, `getAssistantSkills`, `bulkAttachToAssistants`, `getSkillAssistants`, `listCompanionFiles`, `getCompanionFile`, `publish`, `unpublish`, `listCategories`, `getConfig`, `getUsers`, `react`, `removeReactions` | `record_event`, `get_events`, `get_events_stats`, `get_skill_stats`, `generate_instructions`, `generate`, `refine` | `listPaginated` |
| `task` | `task` | `get` | - | - |
| `tool` | - (gap) | - | `invoke` | - |
| `usage_attribution` | - (gap) | - | `get_totals`, `get_status`, `get_cli_summary`, `get_settings`, `get_shared_projects`, `get_shared_project`, `get_repository_groups`, `get_repository_group`, `get_people`, `get_person`, `get_breakdown` | - |
| `user` | `user` | `aboutMe`, `getData`, `listAdminUsers`, `getAdminUser`, `updateAdminUser`, `getUserProjects`, `assignUserToProject`, `removeUserFromProject`, `updateUserProjectRole`, `setDefaultProject`, `clearDefaultProject`, `deactivateUser`, `reactivateUser`, `remapUser`, `getAdminUserConversation` | - | - |
| `vendor_assistant` | - (gap) | - | `get_assistant_settings`, `get_assistants`, `get_assistant`, `get_assistant_version`, `get_assistant_aliases`, `install_assistants`, `uninstall_assistant` | - |
| `vendor_guardrail` | - (gap) | - | `get_guardrail_settings`, `get_guardrails`, `get_guardrail`, `get_guardrail_version`, `get_guardrail_versions`, `install_guardrails`, `uninstall_guardrail` | - |
| `vendor_knowledgebase` | - (gap) | - | `get_knowledgebase_settings`, `get_knowledgebases`, `get_knowledgebase`, `install_knowledgebases`, `uninstall_knowledgebase` | - |
| `vendor_runtime` | - (gap) | - | `get_runtime_settings`, `get_runtimes`, `get_runtime`, `get_endpoints`, `install_endpoints`, `uninstall_endpoint`, `get_endpoint` | - |
| `vendor_workflow` | - (gap) | - | `get_workflow_settings`, `get_workflows`, `get_workflow`, `get_workflow_aliases`, `install_workflows`, `uninstall_workflow` | - |
| `webhook` | - (gap) | - | `trigger`, `validate_msgraph_subscription` | - |
| `workflow` | `workflow` | `getPrebuilt`, `update`, `list`, `get`, `delete`, `run`, `evaluate`, `executions` | `create_workflow`, `dry_run_workflow`, `dry_run_saved_workflow`, `generate`, `publish`, `marketplace_validate`, `unpublish`, `list_versions`, `rollback` | `create`, `dryRun` |
| `workflow_execution` | `workflow_execution` | `list`, `create`, `get`, `states`, `deleteAll`, `abort`, `resume` | `delete`, `get_transition_to`, `get_thoughts` | - |
| `workflow_execution_state` | `workflow_execution_state` | `list`, `getOutput` | - | - |
| `workspace` | - (gap) | - | `create`, `get_by_conversation`, `list_files`, `write_file`, `read_file`, `delete_file`, `execute_script` | - |

Workflow save results, dry-run and findings (both SDKs, same behaviour unless noted):

- `create_workflow`/`update` (Python) and `create`/`update` (Node) return a typed save result: `message`, `warnings`, `coverage` (with `cap_reached`), `warnings_truncated` (number of warnings omitted; 0 when none). Python's `WorkflowSaveResult` is a `dict` of the saved workflow, as the old return value was, with those fields as attributes and `data` returning the same dict. Node keeps the raw response keys on the result and types `data` and `id`.
- The typed contract error is opt-in: `typed_errors=True` (Python, raises `ContractValidationError`) or `{ typedErrors: true }` (Node, throws `ContractValidationError`, the same name in both SDKs). Without it, errors are unchanged. Both carry `errors`, `warnings`, `coverage` and `warnings_truncated` (number of warnings omitted; 0 when none).
- `dry_run_workflow` (Python) and `dryRun` (Node) validate a configuration against `POST /v1/workflows/validate` without saving, and always raise the typed error. Python returns a `WorkflowDryRunResult` (no `data`, always truthy); Node returns the save result type. Node `dryRun` accepts `null` for `name` and `description`. The method names follow the usual Python/Node naming split, so they sit in the Python only and Node only columns. A 404 may mean an older backend without that endpoint.
- `dry_run_saved_workflow` (Python only, gap) validates proposed changes to a saved workflow against `POST /v1/workflows/{workflow_id}/validate` without saving. It takes a `WorkflowUpdateRequest`, sends `error_format=json`, always raises `ContractValidationError` and returns a `WorkflowDryRunResult`. Node has no matching method yet; add one next to `dryRun` in `sdk/codemie-nodejs/src/services/workflow.ts`.
- Executions expose `findings`, `findings_total` and `dropped_count` in both SDKs. Python adds `WorkflowExecution.findings_by_state()`; in Node the exported `groupFindingsByState(findings)` does the same. Findings depend on an unmerged backend branch: until it ships, they are empty.
- Executions expose an optional `recovery` block, returned on a single get for `NEEDS_TRIAGE` and `RECOVERING` executions only. Python: `RecoveryView | None` with `datetime` time fields. Node: `RecoveryView | null | undefined` with date strings; the key is omitted when the body has none. `abort` works for both statuses in both SDKs.
- Resume 403, 409 and 503 raise no typed error in either SDK: Python raises `requests.HTTPError` (`response.status_code`), Node throws `ApiError` (`statusCode`, plus `retryAfter` from a `Retry-After` header). A retryable 503 carries the message "workflow recovery is unavailable" and no code field, so callers key on the HTTP status.
- `input_schema`, `save_validation`, `runtime_validation` and `require_input_contracts` are YAML keys inside `yaml_config` in both SDKs; they round-trip through create, update and get because `yaml_config` is passed through unchanged. The Python workflow builder also accepts them. Node has no workflow builder, so this is not a gap in the Node client.
- Runtime findings: Node leaves `findings_total` and `dropped_count` `undefined` when the backend omits them, as Python keeps `None`; explicit zeros stay `0`. Node `groupFindingsByState` accepts a missing list and returns `{}`.
- Wiring these results into infrastructure-as-code tooling is a follow-up outside this repository. It is not a parity gap.

Python-only modules (no Node counterpart yet): `a2a`, `activity_event`, `admin`, `budgets`, `codemie_guardrails`, `cost_center`, `customer_config_service`, `dynamic_config`, `export`, `marketplace_management`, `mcp_configs`, `mermaid`, `project_budget_groups`, `provisioning`, `tool`, `usage_attribution`, `webhook`, `workspace`, and the `vendor_*` services. The table is kept by hand (no generator exists); refresh it against `sdk/codemie-python/src/codemie_sdk/services/` and `sdk/codemie-nodejs/src/services/` when you change either.
