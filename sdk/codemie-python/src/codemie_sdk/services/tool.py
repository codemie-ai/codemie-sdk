"""Direct tool invocation service.

Wraps:
  POST /v1/tools/{tool_name}/invoke - run one tool without an assistant
"""

from ..models.tool import ToolInvokeRequest, ToolInvokeResponse
from ..utils import ApiRequestHandler, TokenSource


class ToolService:
    """Service for invoking a single tool directly."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the tool service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token source
            verify_ssl: Whether to verify SSL certificates. Default: True
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def invoke(self, tool_name: str, request: ToolInvokeRequest) -> ToolInvokeResponse:
        """Invoke a tool directly.

        Args:
            tool_name: Name of the tool to run
            request: Project, model and tool arguments for the run

        Returns:
            ToolInvokeResponse with the tool output, or the tool's own error text

        Raises:
            requests.HTTPError: On non-2xx, for example 403 when the platform
                blocks direct invocation of that tool.
        """
        return self._api.post(
            f"/v1/tools/{tool_name}/invoke",
            ToolInvokeResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )
