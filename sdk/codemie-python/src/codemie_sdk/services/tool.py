"""Direct tool invocation service.

Wraps:
  POST /v1/tools/{tool_name}/invoke - run one tool without an assistant
"""

from urllib.parse import quote

from ..exceptions import InvalidRequestError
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

    @staticmethod
    def _path(tool_name: str) -> str:
        """Invoke path with the tool name quoted as one segment.

        An empty name, ``.`` or ``..`` raises ``InvalidRequestError``: quoting leaves dots
        as they are, and the URL would resolve such a name to another route.
        """
        if tool_name in ("", ".", ".."):
            raise InvalidRequestError(
                f'tool name must not be empty, "." or "..": got {tool_name!r}',
                code="INVALID_REQUEST",
            )
        return f"/v1/tools/{quote(tool_name, safe='')}/invoke"

    def invoke(self, tool_name: str, request: ToolInvokeRequest) -> ToolInvokeResponse:
        """Invoke a tool directly.

        Args:
            tool_name: Name of the tool to run
            request: Project, model and tool arguments for the run

        Returns:
            ToolInvokeResponse with the tool output, or the tool's own error text

        Raises:
            InvalidRequestError: If ``tool_name`` is empty, ``.`` or ``..``
            requests.HTTPError: On non-2xx, for example 403 when the platform
                blocks direct invocation of that tool.
        """
        return self._api.post(
            self._path(tool_name),
            ToolInvokeResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )
