# Changelog

Changes to the `codemie-sdk-python` package. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

This file is kept by hand. `docs/RELEASING.md` does not say that a release reads it.

## Unreleased (intended for 0.2.0)

The package is below 1.0, so the breaking changes below ship in a minor version. The base version in `pyproject.toml` is still 0.1.0; raise it when you start the 0.2.0 line, as `docs/RELEASING.md` describes.

### Breaking

- `ProjectListItem.spending` is now `ProjectSpendingSummary | None` (`current_spending`, `budget_limit`, `total_percent`, `spend_unavailable`, `spend_partial`, `spend_missing_amount`). It was `float | None`, which did not match the platform response.
- `ProjectListItem.budgets` defaults to `None` when the platform omits it. It defaulted to `[]`, which looked the same as "no budgets".
- `ProjectBudgetItem` gains the spend flags `spend_unavailable`, `spend_partial` and `spend_missing_amount`.
- `get_project_detail` and `project_exists` percent-encode the project name in the request path. Names with `/`, `?`, `#` or a space used to produce a wrong URL. A name that already contains an escape such as `%20` is now encoded again.

- `list_projects` with `has_assigned_budgets=True` or `budget_category` raises `ProjectBudgetError` (`kind="unavailable"`) when the platform has budget enforcement off, instead of the HTTP 400. Calls without a budget filter are unchanged.
- The spend flags `spend_unavailable`, `spend_partial` and `spend_missing_amount` on the project spend models default to `None` when the platform omits them. They defaulted to `False`. The cost center and user models keep `False`.

### Added

- `include_spending` on `list_projects` and `get_project_detail`. It is off by default: the platform computes spend once per reset period for each project on the page, up to 100 projects. A `spending` section that is `None` means "not provided". It cannot be told apart from "no access" or "budget management is off".
- `ProjectDetailResponse.spending` and `.spending_widget`. New models, exported from `codemie_sdk`: `ProjectSpendingSummary`, `ProjectSpendingDetail`, `ProjectSpendingWidget`, `SpendingWidgetColumn`, `SpendingWidgetRow`, `SpendingWidgetData`, `SpendAnnotations`.
- Typed methods on `ProjectBudgetGroupsService` (`client.project_budget_groups`), which address a project by name with the caller's own token:
  - `get_budget(project_name)` returns the active budget group.
  - `get_members(project_name)` returns the members of every category budget of the group.
  - `remove(project_name)` deletes the active group.
  - `assign(project_name, total_amount, budget_duration, categories=None, category_amounts=None)`. With `category_amounts` the total is their sum, so `total_amount` must be `None`, or equal to the sum (otherwise `invalid_request`), and platform must be named.
    Creates a group from a total, a duration and either percentages (`categories`) or per-category amounts (`category_amounts`), never both. The part of 100 not given to the named categories goes to `platform`, and is added to `platform` when it is named; with all three categories named the percentages must sum to 100. No split means 100% `platform`. Invalid input makes no HTTP call. An existing active group is refused.
  - `reset(project_name)` and `rebalance(project_name)` return the updated group.
  - `ProjectBudgetError` with `kind` (`invalid_request`, `no_budget`, `already_has_budget`, `multiple_active_groups`, `unavailable`, `access_denied`), `status`, `reason`, `has_ungrouped_budgets`, `project` and `cause`, plus the models `ProjectBudgetGroup` and `ProjectBudgetMember`. An unknown project raises `NotFoundError` naming the project, not a `ProjectBudgetError`.
  - Platform 403 answers map to `unavailable` (budget management is off) or `access_denied`. Other failures propagate unchanged. The SDK makes no role checks.
- The raw methods `list_by_project`, `get`, `create`, `update` and `delete` are unchanged.

### Known limitations

- About 20 other `ProjectService` methods still build unencoded `/v1/projects/{name}...` paths: `update_project`, `delete_project`, the allowed-models calls, the user model override calls, `transfer_ownership`, the user assignment calls and the CSV import calls. A project name with a reserved character fails there as before.
- The SDK sets no request timeout on the budget calls, and the latency of `reset` and `rebalance` is unmeasured. A timed-out reset or rebalance POST propagates as the API error without a read-back, although the action may have been applied.
- A failed `assign` create is never retried or read back. The error is thrown as it arrived, and the group may still have been created. When budgets outside a group were listed, the error is `already_has_budget` with `has_ungrouped_budgets` true and the platform's reason kept.
- Any 409 on the `assign` create is reported as "already has a budget", because the platform gives no code to tell conflicts apart.
- Every budget action reads the whole group history of the project until the platform offers an active-only filter.
- Increase, decrease and set total are not available.
- `assign` makes one extra project-list read before the create when the project has no active group. A budget outside any group whose category the request names is refused before the create (`already_has_budget`, `has_ungrouped_budgets` true), so no create is sent.
