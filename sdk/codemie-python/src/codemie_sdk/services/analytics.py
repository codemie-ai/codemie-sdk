"""Analytics service implementation."""

import json
from typing import Literal
from urllib.parse import quote

from ..models.analytics import (
    MetricResponse,
    AnalyticsDetailResponse,
    AnalyticsQueryParams,
    CliAnalyticsCostResponse,
    CliAnalyticsQueryParams,
    CliAnalyticsRepositoriesResponse,
    CliAnalyticsSessionDetailResponse,
    CliAnalyticsSessionsQueryParams,
    CliAnalyticsSessionsResponse,
    CliAnalyticsUsersResponse,
    CliEnrichedUserQueryParams,
    CliInsightsUserDetailQueryParams,
    HostedUsageAppResponse,
    HostedUsageListResponse,
    HostedUsageQueryParams,
    PaginatedAnalyticsQueryParams,
    RunAttributesQueryParams,
    SummariesResponse,
    TabularResponse,
    UsersListResponse,
)
from ..utils import ApiRequestHandler, TokenSource


# Headers a metric may carry: the ones the backend turns into metric attributes. Any other
# header, the client's own Authorization above all, stays under the control of the client.
METRIC_HEADERS = frozenset(
    {
        "x-codemie-cli",
        "x-codemie-client",
        "x-codemie-chrome-extension",
        "x-codemie-repository",
        "x-codemie-branch",
        "x-codemie-project",
    }
)


class AnalyticsService:
    """Service for managing CodeMie analytics."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the analytics service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def get_summaries(
        self, params: AnalyticsQueryParams | None = None
    ) -> SummariesResponse:
        """Get overall platform summary metrics.

        Args:
            params: Query parameters (time filters, user/project filters)

        Returns:
            SummariesResponse with metrics array including total input tokens,
            cached input tokens, output tokens, and money spent
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/summaries",
            SummariesResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_headroom_summary(
        self, params: AnalyticsQueryParams | None = None
    ) -> SummariesResponse:
        """Get Headroom (token compression) summary metrics.

        Args:
            params: Query parameters (time filters, user/project filters)

        Returns:
            SummariesResponse with Headroom savings metrics
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/headroom/summary",
            SummariesResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_headroom_by_strategy(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get Headroom savings broken down by compression strategy.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with one row per strategy and pagination metadata
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/headroom/by-strategy",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_headroom_timeseries(
        self, params: AnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get Headroom savings over time.

        Args:
            params: Query parameters (time filters, user/project filters)

        Returns:
            TabularResponse with Headroom savings per time bucket
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/headroom/timeseries",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_summary(
        self, params: AnalyticsQueryParams | None = None
    ) -> SummariesResponse:
        """Get CLI-specific summary metrics.

        Args:
            params: Query parameters (time filters, user/project filters)

        Returns:
            SummariesResponse with CLI metrics including unique users, repos,
            sessions, file operations, and code statistics
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/cli-summary",
            SummariesResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_routing_summary(
        self, params: AnalyticsQueryParams | None = None
    ) -> SummariesResponse:
        """Get routing summary metrics.

        Requires the routing analytics feature to be enabled on the deployment.

        Args:
            params: Query parameters (time filters, user/project filters). A
                start date without an end date covers the period up to now.

        Returns:
            SummariesResponse with routing metrics including the request count,
            the classifier cost and the potential savings
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/routing/summary",
            SummariesResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_hosted_application_usage(
        self, app_id: str, view: Literal["daily_30d", "weekly_6m"] = "daily_30d"
    ) -> HostedUsageAppResponse:
        """Get the usage of one hosted application.

        Only the people who manage the application, platform admins and auditors may
        read it; any other caller gets the same 404 as for an unknown id.

        Args:
            app_id: Hosted application id
            view: ``daily_30d`` (last 30 days, by day) or ``weekly_6m`` (last 6
                months, by week)

        Returns:
            HostedUsageAppResponse with opens and unique users for the window, the
            zero-filled buckets, and the all-time unique users and last open
        """
        return self._api.get(
            f"/v1/analytics/hosted-applications/{quote(app_id, safe='')}/usage",
            HostedUsageAppResponse,
            params={"view": view},
            wrap_response=False,
        )

    def get_hosted_applications_usage(
        self, params: HostedUsageQueryParams | None = None
    ) -> HostedUsageListResponse:
        """Get opens and unique users per hosted application.

        What is listed follows the caller's analytics role. Applications without
        opens in the period are not listed.

        Args:
            params: Query parameters (time filters, user/project filters, ``sort``
                by ``opens`` or ``unique_users``, zero-indexed pagination)

        Returns:
            HostedUsageListResponse with one row per application
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/hosted-applications/usage",
            HostedUsageListResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_assistants_chats(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get assistants chats analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with assistant performance metrics including chat statistics,
            error rates, token consumption, and costs
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/assistants-chats",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_assistants_requests(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get assistant requests analytics.

        Args:
            params: Query parameters (filters + pagination); ``assistant_id``
                limits the rows to one assistant, ``client_source`` to one client,
                ``attributes`` (set on ``RunAttributesQueryParams``) to requests that
                carry those run attributes

        Returns:
            TabularResponse with one row per assistant request, newest first,
            including conversation and request identifiers, tokens, cost,
            execution time, status and the run ``attributes`` column
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/assistants-requests",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_workflows(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get workflows analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with workflow execution metrics including total runs,
            success/failure rates, costs, and performance statistics
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/workflows",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_workflows_executions(
        self, params: RunAttributesQueryParams | None = None
    ) -> TabularResponse:
        """Get per-execution workflow analytics, one row per workflow execution.

        Args:
            params: Query parameters (filters + pagination); ``params.attributes``
                narrows the rows to executions that carry those run attributes

        Returns:
            TabularResponse with one row per execution, including the run
            ``attributes`` column
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/workflows-executions",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_attributes_usage(
        self,
        attribute_key: str | None = None,
        params: RunAttributesQueryParams | None = None,
    ) -> TabularResponse:
        """Get usage grouped by the values of one run attribute key.

        Args:
            attribute_key: Run attribute key to break usage down by. The server
                requires it; when omitted it answers 422.
            params: Query parameters (filters + pagination); ``params.attributes``
                narrows the rows to runs that also carry those attributes

        Returns:
            TabularResponse with one row per attribute value (value, conversations,
            workflow_executions, total_tokens, total cost, unique_users, last_used)
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        if attribute_key is not None:
            query_params["attribute_key"] = attribute_key
        return self._api.get(
            "/v1/analytics/attributes-usage",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_tools_usage(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get tool usage analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with tool usage metrics including invocation counts,
            user adoption, agent usage, and error tracking
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/tools-usage",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_webhooks_invocation(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get webhooks invocation statistics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with webhook usage patterns showing invocation counts
            per user and webhook alias
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/webhooks-invocation",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_mcp_servers(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top MCP servers analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with MCP server usage distribution showing
            percentage share of each server
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/mcp-servers",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_mcp_servers_by_users(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get MCP servers usage by users.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with individual user adoption and usage of MCP servers
            showing which users are utilizing which servers
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/mcp-servers-by-users",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_projects_spending(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get money spent by projects.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with project-level spending ranked by amount
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/projects-spending",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_budget_usage(self) -> TabularResponse:
        """Get the caller's budget usage.

        Returns:
            TabularResponse with one row per budget category: the default
            project's rows first, then the caller's personal rows, then the
            other projects the caller belongs to. Each row has current
            spending, reset date, budget limit and percentage used
        """
        return self._api.get(
            "/v1/analytics/budget_usage",
            TabularResponse,
            wrap_response=False,
        )

    def get_user_project_spending(self, users: str) -> TabularResponse:
        """Get a user's spend broken down by project (admin view).

        Args:
            users: Email of the target user

        Returns:
            TabularResponse with one row per project the user belongs to, holding
            spend and configured limit per budget category
        """
        return self._api.get(
            "/v1/analytics/user-project-spending",
            TabularResponse,
            params={"users": users},
            wrap_response=False,
        )

    def get_llms_usage(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top LLMs usage analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with LLM model usage distribution showing
            preference patterns across different models
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/llms-usage",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_llms_expenses(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get LLM expenses broken down by model.

        Args:
            params: Query parameters (filters + pagination). With
                ``client_source`` set the endpoint keeps the model rows but
                reports no cost: every ``total_cost_usd`` is ``None``.

        Returns:
            TabularResponse with one row per model (``model_name``,
            ``total_cost_usd``) ordered by cost
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/llms-expenses",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_users_spending(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get money spent by users.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with individual user spending ranked by amount
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/users-spending",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_platform_spending_by_users(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get platform money spent by users.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with one row per user for assistants, workflows and
            datasources spending (CLI spending is not included)
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/spending/by-users/platform",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_spending_by_users(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI money spent by users.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with one row per user for CLI proxy usage only
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/spending/by-users/cli",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_project_member_spending(
        self, project: str, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the spend of each member of one project.

        Args:
            project: Name of the project to read (the platform requires exactly one)
            params: Optional time filters and pagination; any ``projects`` value in it
                is replaced by ``project``

        Returns:
            TabularResponse with one row per project member, holding spend and
            configured limit per budget category for the current budget cycle

        Raises:
            ValueError: ``project`` is empty or names more than one project
        """
        project = project.strip() if isinstance(project, str) else ""
        if not project or "," in project:
            raise ValueError("project must be the name of exactly one project")
        query_params = params.model_dump(exclude_none=True) if params else {}
        query_params["projects"] = project
        return self._api.get(
            "/v1/analytics/project-member-spending",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_power_users(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get power users analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with assistant and workflow creation, update and
            deletion counts per user
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/power-users",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_top_agents_usage(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top assistants usage analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with invocations, money spent, unique users and most
            recent user per assistant
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/top-agents-usage",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_top_workflow_usage(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top workflow usage analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with invocations, money spent, unique users and most
            recent user per workflow
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/top-workflow-usage",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_published_to_marketplace(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get published to marketplace analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with the number of assistants each user published to
            the marketplace and the last one published
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/published-to-marketplace",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_routing_requested_model_distribution(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the distribution of requests over the routers (requested models).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with the request count per requested model. The
            platform answers 404 when the routing analytics feature is off.
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/routing/requested-model-distribution",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_routing_activity(
        self, params: AnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get routing request volume over time.

        Args:
            params: Query parameters (time filters, user/project filters)

        Returns:
            TabularResponse with one row per 3-hour interval and the number of
            requests per routing tier. The platform answers 404 when the routing
            analytics feature is off.
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/routing/activity",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_routing_paths(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the routing paths: router, routed model and tier.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with request count and actual, estimated maximum and
            potential savings cost per path. The platform answers 404 when the
            routing analytics feature is off.
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/routing/paths",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_budget_soft_limit(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get soft budget limit violations.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with users who have exceeded soft budget limits
            (warning threshold)
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/budget-soft-limit",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_budget_hard_limit(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get hard budget limit violations.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with users who have reached or exceeded hard budget
            limits (enforcement threshold)
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/budget-hard-limit",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_users_activity(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get most active users analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with comprehensive user activity metrics including
            spending, recent projects, and token consumption
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/users-activity",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_projects_activity(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get most active projects analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with project activity metrics including spending,
            active user counts, and token consumption
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/projects-activity",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_agents_usage(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top agents usage analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with agent usage analytics including invocations,
            spending, user adoption, tool usage, and error tracking
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/agents-usage",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_agents(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top CLI agents analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with CLI agent usage distribution showing
            percentage share of each agent
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/cli-agents",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_llms(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top CLI LLMs analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with LLM model usage distribution in CLI context
            showing percentage share
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/cli-llms",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_users(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get most active CLI users analytics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with CLI user activity showing total invocation
            counts per user
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/cli-users",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_errors(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get top error codes for CLI.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with most common CLI error codes with occurrence
            counts for troubleshooting
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/cli-errors",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_repositories(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get repository statistics.

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with repository-level metrics including code changes,
            token consumption, and branch activity
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/cli-repositories",
            TabularResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_cli_insights_user_detail(
        self, params: CliInsightsUserDetailQueryParams
    ) -> AnalyticsDetailResponse:
        """Get the CLI Insights drilldown for one user.

        Args:
            params: ``user_name`` (required), optional ``user_id`` and the
                dashboard filters (time period or dates, projects); the shared
                ``users`` filter is rejected, name the user with ``user_name``

        Returns:
            AnalyticsDetailResponse with the user's detail payload

        Raises:
            requests.HTTPError: 404 when the identifier matches no CodeMie user
                and no activity in the period
        """
        return self._api.get(
            "/v1/analytics/cli-insights-user-detail",
            AnalyticsDetailResponse,
            params=params.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def _get_cli_insights_table(
        self, path: str, params: PaginatedAnalyticsQueryParams | None
    ) -> TabularResponse:
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            path, TabularResponse, params=query_params, wrap_response=False
        )

    def _get_cli_insights_user_drilldown(
        self,
        path: str,
        params: CliInsightsUserDetailQueryParams,
        response_model: type[SummariesResponse] | type[TabularResponse],
    ):
        return self._api.get(
            path,
            response_model,
            params=params.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def get_cli_tools(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI tool usage (CLI Insights Most Used Tools).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with ``tool_name`` and ``session_count`` rows
        """
        return self._get_cli_insights_table("/v1/analytics/cli-tools", params)

    def get_cli_insights_weekday_pattern(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI activity per weekday (CLI Insights Activity by Weekday).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with ``weekday`` and ``activity_count`` rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-weekday-pattern", params
        )

    def get_cli_insights_hourly_usage(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI activity per hour of day (CLI Insights Activity by Hour).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with ``hour`` and ``activity_count`` rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-hourly-usage", params
        )

    def get_cli_insights_session_depth(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the prompts-per-session distribution (CLI Insights Session Depth).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with ``range`` and ``count`` rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-session-depth", params
        )

    def get_cli_insights_top_users_by_cost(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the highest-cost CLI users (CLI Insights Top Users by Cost).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with one row per user and its CLI ``total_cost``
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-top-users-by-cost", params
        )

    def get_cli_insights_top_projects_by_cost(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the highest-cost CLI projects (CLI Insights Top Projects by Cost).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with one row per project and its CLI ``total_cost``
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-top-projects-by-cost", params
        )

    def get_cli_insights_top_spenders(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get the ranked CLI spenders (CLI Insights Top Spenders table).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with ``rank``, sessions, net lines and ``total_cost``
            per user
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-top-spenders", params
        )

    def get_cli_insights_users(
        self, params: PaginatedAnalyticsQueryParams | None = None
    ) -> TabularResponse:
        """Get all CLI users, alphabetically (CLI Insights All Users table).

        Args:
            params: Query parameters (filters + pagination)

        Returns:
            TabularResponse with sessions, lines and ``total_cost`` per user
        """
        return self._get_cli_insights_table("/v1/analytics/cli-insights-users", params)

    def get_cli_insights_by_enriched_user_country(
        self, params: CliEnrichedUserQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI users and cost per country (user enrichment).

        Args:
            params: Query parameters (filters + pagination + ``top_n``)

        Returns:
            TabularResponse with ``country``, ``user_count`` and ``total_cost`` rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-by-enriched-user-country", params
        )

    def get_cli_insights_by_enriched_user_city(
        self, params: CliEnrichedUserQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI users and cost per city (user enrichment).

        Args:
            params: Query parameters (filters + pagination + ``top_n``)

        Returns:
            TabularResponse with city, ``user_count`` and ``total_cost`` rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-by-enriched-user-city", params
        )

    def get_cli_insights_by_enriched_user_job_title(
        self, params: CliEnrichedUserQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI users and cost per job title (user enrichment).

        Args:
            params: Query parameters (filters + pagination + ``top_n``)

        Returns:
            TabularResponse with job title, ``user_count`` and ``total_cost`` rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-by-enriched-user-job-title", params
        )

    def get_cli_insights_by_enriched_user_primary_skill(
        self, params: CliEnrichedUserQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI users and cost per primary skill (user enrichment).

        Args:
            params: Query parameters (filters + pagination + ``top_n``)

        Returns:
            TabularResponse with primary skill, ``user_count`` and ``total_cost``
            rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-by-enriched-user-primary-skill", params
        )

    def get_cli_insights_by_enriched_user_job_title_group(
        self, params: CliEnrichedUserQueryParams | None = None
    ) -> TabularResponse:
        """Get CLI users and cost per job title group (user enrichment).

        Args:
            params: Query parameters (filters + pagination + ``top_n``)

        Returns:
            TabularResponse with job title group, ``user_count`` and ``total_cost``
            rows
        """
        return self._get_cli_insights_table(
            "/v1/analytics/cli-insights-by-enriched-user-job-title-group", params
        )

    def get_cli_insights_user_key_metrics(
        self, params: CliInsightsUserDetailQueryParams
    ) -> SummariesResponse:
        """Get the Key Metrics cards of one CLI user (user detail dialog).

        Args:
            params: ``user_name`` (required), optional ``user_id`` and the
                dashboard filters (time period or dates, projects)

        Returns:
            SummariesResponse with the user's metrics (cost, sessions, prompts, ...)

        Raises:
            requests.HTTPError: 404 when the identifier matches no CodeMie user
                and no activity in the period
        """
        return self._get_cli_insights_user_drilldown(
            "/v1/analytics/cli-insights-user-key-metrics", params, SummariesResponse
        )

    def send_metric(
        self,
        name: str,
        attributes: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> MetricResponse:
        """Post one custom metric, as the CodeMie CLI does for its session documents.

        Args:
            name: Metric name; with the ``X-CodeMie-Client`` header the backend keeps it as
                sent, without it the backend prefixes it with ``frontend_``
            attributes: Metric attributes; the backend adds the user from the token
            headers: Extra request headers the backend turns into attributes: ``X-CodeMie-CLI``,
                ``X-CodeMie-Client``, ``X-CodeMie-Chrome-Extension``, ``X-CodeMie-Repository``,
                ``X-CodeMie-Branch`` and ``X-CodeMie-Project`` (names match in any case)

        Returns:
            MetricResponse saying the metric was accepted

        Raises:
            ValueError: When ``headers`` holds any other header, so metric metadata cannot
                replace the client's own credentials
        """
        rejected = [
            name for name in headers or {} if name.lower() not in METRIC_HEADERS
        ]
        if rejected:
            raise ValueError(
                f"Only the telemetry headers {sorted(METRIC_HEADERS)} can be sent with a "
                f"metric, not {rejected}"
            )
        return self._api.post(
            "/v1/metrics",
            MetricResponse,
            json_data={"name": name, "attributes": attributes or {}},
            extra_headers=headers,
            wrap_response=False,
        )

    def get_cli_insights_user_workflow_intent(
        self, params: CliInsightsUserDetailQueryParams
    ) -> SummariesResponse:
        """Get the Workflow Intent of one CLI user (user detail dialog).

        Args:
            params: ``user_name`` (required), optional ``user_id`` and the
                dashboard filters (time period or dates, projects)

        Returns:
            SummariesResponse with the primary intent and its signal strength

        Raises:
            requests.HTTPError: 404 when the identifier matches no CodeMie user
                and no activity in the period
        """
        return self._get_cli_insights_user_drilldown(
            "/v1/analytics/cli-insights-user-workflow-intent",
            params,
            SummariesResponse,
        )

    def get_cli_insights_user_tools(
        self, params: CliInsightsUserDetailQueryParams
    ) -> TabularResponse:
        """Get the tools one CLI user used (user detail dialog).

        Args:
            params: ``user_name`` (required), optional ``user_id`` and the
                dashboard filters (time period or dates, projects)

        Returns:
            TabularResponse with ``tool_name`` and ``usage_count`` rows

        Raises:
            requests.HTTPError: 404 when the identifier matches no CodeMie user
                and no activity in the period
        """
        return self._get_cli_insights_user_drilldown(
            "/v1/analytics/cli-insights-user-tools", params, TabularResponse
        )

    def get_cli_insights_user_models(
        self, params: CliInsightsUserDetailQueryParams
    ) -> TabularResponse:
        """Get the models one CLI user used (user detail dialog).

        Args:
            params: ``user_name`` (required), optional ``user_id`` and the
                dashboard filters (time period or dates, projects)

        Returns:
            TabularResponse with ``model_name`` and ``count`` rows

        Raises:
            requests.HTTPError: 404 when the identifier matches no CodeMie user
                and no activity in the period
        """
        return self._get_cli_insights_user_drilldown(
            "/v1/analytics/cli-insights-user-models", params, TabularResponse
        )

    def get_cli_insights_user_repositories(
        self, params: CliInsightsUserDetailQueryParams
    ) -> TabularResponse:
        """Get the repositories and branches of one CLI user (user detail dialog).

        Args:
            params: ``user_name`` (required), optional ``user_id`` and the
                dashboard filters (time period or dates, projects)

        Returns:
            TabularResponse with repository, branch, client, sessions and net
            lines rows

        Raises:
            requests.HTTPError: 404 when the identifier matches no CodeMie user
                and no activity in the period
        """
        return self._get_cli_insights_user_drilldown(
            "/v1/analytics/cli-insights-user-repositories", params, TabularResponse
        )

    def get_users(
        self, params: AnalyticsQueryParams | None = None
    ) -> UsersListResponse:
        """Get users list.

        Args:
            params: Query parameters (time filters, user/project filters)

        Returns:
            UsersListResponse with list of unique users
        """
        query_params = params.model_dump(exclude_none=True) if params else {}
        return self._api.get(
            "/v1/analytics/users",
            UsersListResponse,
            params=query_params,
            wrap_response=False,
        )

    def get_leaderboard_summary(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/summary — summary metrics card."""
        return self._api.get(
            "/v1/analytics/leaderboard/summary",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_scores(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/scores — score distribution."""
        return self._api.get(
            "/v1/analytics/leaderboard/scores",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_tiers(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/tiers — tier distribution."""
        return self._api.get(
            "/v1/analytics/leaderboard/tiers",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_top_performers(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/top-performers — top performers panel."""
        return self._api.get(
            "/v1/analytics/leaderboard/top-performers",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_dimensions(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/dimensions — average scores by dimension."""
        return self._api.get(
            "/v1/analytics/leaderboard/dimensions",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_entries(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/entries — ranked users table."""
        return self._api.get(
            "/v1/analytics/leaderboard/entries",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_seasons(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/seasons — seasons list."""
        return self._api.get(
            "/v1/analytics/leaderboard/seasons",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_projects(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/projects — project filter list."""
        return self._api.get(
            "/v1/analytics/leaderboard/projects",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def get_leaderboard_framework(self, **kwargs) -> dict:
        """GET /v1/analytics/leaderboard/framework — dimension definitions."""
        return self._api.get(
            "/v1/analytics/leaderboard/framework",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    def send_cli_hook_events(
        self, events: list[dict], project: str | None = None
    ) -> dict:
        """POST /v1/analytics/cli-analytics/event-hooks — ingest CLI plugin hook events.

        The events are sent as NDJSON (one JSON object per line), the format the
        codemie-code analytics plugin uses. The authenticated user becomes the
        events' sender. Events with an ``event_id`` already stored are skipped.

        Args:
            events: Hook events, e.g. ``{"type": "agent.session.start", "session_id": ...}``
            project: Project name sent as ``X-CodeMie-Project``; the server discards
                the batch (HTTP 200) when it is missing, unknown or has CLI analytics
                disabled. None sends no header.

        Returns:
            Ingest response body: an empty object on success, or the discard body
            ``{"accepted": 0, "dropped": N, "reason": ...}`` (never raised on)
        """
        body = "\n".join(json.dumps(event) for event in events) + "\n"
        headers = {"Content-Type": "application/x-ndjson"}
        if project is not None:
            headers["X-CodeMie-Project"] = project
        return self._api.post(
            "/v1/analytics/cli-analytics/event-hooks",
            dict,
            data=body.encode("utf-8"),
            extra_headers=headers,
            wrap_response=False,
        )

    def get_cli_sessions(self, **kwargs) -> dict:
        """GET /v1/analytics/cli-analytics/sessions — CLI Analytics session list.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users,
                projects, page, per_page, sort_by, search, framework, branch)

        Returns:
            Response with ``data.sessions`` (one row per session) and paging fields
        """
        return self._api.get(
            "/v1/analytics/cli-analytics/sessions",
            dict,
            params=kwargs if kwargs else None,
            wrap_response=False,
        )

    # ── CLI Analytics: /v1/analytics/cli-analytics/* ─────────────────────────

    def ingest_cli_analytics_event_hooks(
        self, events: list[dict], project: str | None = None
    ) -> None:
        """POST /v1/analytics/cli-analytics/event-hooks — send CLI hook events.

        The endpoint takes NDJSON (one event per line); each event is posted as
        its own single-line body.

        Args:
            events: Hook events, e.g. ``agent.session.start``, ``agent.usage.request``
            project: Project name sent as ``X-CodeMie-Project``. The server stores the
                batch only for an existing project with CLI analytics enabled that the
                sender may use; otherwise it answers HTTP 200 and discards it.
        """
        headers = {"Content-Type": "application/x-ndjson"}
        if project is not None:
            headers["X-CodeMie-Project"] = project
        for event in events:
            self._api.post(
                "/v1/analytics/cli-analytics/event-hooks",
                dict,
                json_data=event,
                wrap_response=False,
                extra_headers=headers,
            )

    def ingest_cli_analytics_logs(
        self, payload: dict, project: str | None = None
    ) -> None:
        """POST /v1/analytics/cli-analytics/logs — send OTLP logs as JSON.

        Args:
            payload: An OTLP ``ExportLogsServiceRequest`` in its JSON form
            project: Project name sent as ``X-CodeMie-Project`` (see
                ``ingest_cli_analytics_event_hooks`` for the server behaviour)
        """
        headers = {"X-CodeMie-Project": project} if project is not None else None
        self._api.post(
            "/v1/analytics/cli-analytics/logs",
            dict,
            json_data=payload,
            extra_headers=headers,
            wrap_response=False,
        )

    def get_cli_analytics_cost(
        self, params: CliAnalyticsQueryParams | None = None
    ) -> CliAnalyticsCostResponse:
        """GET /v1/analytics/cli-analytics/cost — session, token and cost totals."""
        return self._api.get(
            "/v1/analytics/cli-analytics/cost",
            CliAnalyticsCostResponse,
            params=params.model_dump(exclude_none=True) if params else {},
            wrap_response=False,
        )

    def get_cli_analytics_users(
        self, params: CliAnalyticsQueryParams | None = None
    ) -> CliAnalyticsUsersResponse:
        """GET /v1/analytics/cli-analytics/users — per-user sessions and tokens."""
        return self._api.get(
            "/v1/analytics/cli-analytics/users",
            CliAnalyticsUsersResponse,
            params=params.model_dump(exclude_none=True) if params else {},
            wrap_response=False,
        )

    def get_cli_analytics_sessions(
        self, params: CliAnalyticsSessionsQueryParams | None = None
    ) -> CliAnalyticsSessionsResponse:
        """GET /v1/analytics/cli-analytics/sessions — paginated session list."""
        return self._api.get(
            "/v1/analytics/cli-analytics/sessions",
            CliAnalyticsSessionsResponse,
            params=params.model_dump(exclude_none=True) if params else {},
            wrap_response=False,
        )

    def get_cli_analytics_session(
        self, trace_id: str
    ) -> CliAnalyticsSessionDetailResponse:
        """GET /v1/analytics/cli-analytics/sessions/{trace_id} — session detail."""
        return self._api.get(
            f"/v1/analytics/cli-analytics/sessions/{trace_id}",
            CliAnalyticsSessionDetailResponse,
            wrap_response=False,
        )

    def get_cli_analytics_repositories(
        self, params: CliAnalyticsQueryParams | None = None
    ) -> CliAnalyticsRepositoriesResponse:
        """GET /v1/analytics/cli-analytics/repositories — per-repository breakdown.

        Without pagination parameters the endpoint returns every repository branch.
        """
        return self._api.get(
            "/v1/analytics/cli-analytics/repositories",
            CliAnalyticsRepositoriesResponse,
            params=params.model_dump(exclude_none=True) if params else {},
            wrap_response=False,
        )
