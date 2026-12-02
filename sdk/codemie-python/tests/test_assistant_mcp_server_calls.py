from types import SimpleNamespace

from codemie_sdk.models.assistant import (
    Assistant,
    MCPServerCheckResponse,
    MCPServerConfig,
    MCPServerDetails,
    ToolKitDetails,
)
from codemie_sdk.services.assistant import AssistantService
from codemie_sdk.services.conversation import ConversationService


MASK = "********"


class DummyApi:
    """Mimics ApiRequestHandler: records the call and parses a canned payload into
    response_model, the way the real helpers do via _parse_response."""

    def __init__(self, payload):
        self.payload = payload
        self.last_call = SimpleNamespace(
            method=None, endpoint=None, params=None, json_data=None, wrap=None
        )

    def _parse(self, response_model):
        if response_model is dict:
            return self.payload
        if getattr(response_model, "__origin__", None) is list:
            model = response_model.__args__[0]
            return [model.model_validate(item) for item in self.payload]
        return response_model.model_validate(self.payload)

    def get(self, endpoint, response_model, params=None, wrap_response=True):
        self.last_call = SimpleNamespace(
            method="GET",
            endpoint=endpoint,
            params=params,
            json_data=None,
            wrap=wrap_response,
        )
        return self._parse(response_model)

    def post(
        self,
        endpoint,
        response_model,
        json_data=None,
        params=None,
        wrap_response=True,
    ):
        self.last_call = SimpleNamespace(
            method="POST",
            endpoint=endpoint,
            params=params,
            json_data=json_data,
            wrap=wrap_response,
        )
        return self._parse(response_model)


def _server():
    return MCPServerDetails(
        name="cli",
        description="CLI server",
        enabled=True,
        config=MCPServerConfig(command="uvx", env={"ALLOWED_DIR": MASK}),
    )


def _assistant_service(payload):
    service = AssistantService("https://your-codemie-host.example.com", "token")
    service._api = DummyApi(payload)
    return service


def test_test_mcp_server_sends_server_and_assistant_id():
    service = _assistant_service({"success": True, "message": "Success"})

    result = service.test_mcp_server(_server(), assistant_id="assistant-1")

    call = service._api.last_call
    assert call.method == "POST"
    assert call.endpoint == "/v1/assistants/mcp/test"
    assert call.json_data["assistant_id"] == "assistant-1"
    assert call.json_data["mcp_server"]["config"]["env"] == {"ALLOWED_DIR": MASK}
    assert call.wrap is False
    assert isinstance(result, MCPServerCheckResponse)
    assert result.success is True


def test_test_mcp_server_omits_assistant_id_when_not_given():
    service = _assistant_service({"success": False, "message": "failed"})

    result = service.test_mcp_server(_server())

    assert "assistant_id" not in service._api.last_call.json_data
    assert result.success is False


def test_get_mcp_tools_passes_assistant_id_as_query_parameter():
    service = _assistant_service(
        [{"toolkit": "MCP", "tools": [{"name": "run_command"}]}]
    )

    result = service.get_mcp_tools(_server(), assistant_id="assistant-1")

    call = service._api.last_call
    assert call.endpoint == "/v1/assistants/mcp_tools"
    assert call.params == {"assistant_id": "assistant-1"}
    assert call.json_data["name"] == "cli"
    assert isinstance(result[0], ToolKitDetails)
    assert [tool.name for tool in result[0].tools] == ["run_command"]


def test_get_mcp_tools_sends_no_query_without_assistant_id():
    service = _assistant_service([{"toolkit": "MCP", "tools": []}])

    service.get_mcp_tools(_server())

    assert service._api.last_call.params is None


def test_assistant_parses_nested_assistants_mcp_servers():
    assistant = Assistant.model_validate(
        {
            "id": "parent",
            "name": "parent",
            "description": "parent",
            "system_prompt": "prompt",
            "project": "demo",
            "nested_assistants": [
                {
                    "id": "sub",
                    "name": "sub",
                    "description": "sub",
                    "project": "demo",
                    "mcp_servers": [_server().model_dump()],
                }
            ],
        }
    )

    nested = assistant.nested_assistants[0]
    assert nested.id == "sub"
    assert nested.mcp_servers[0].config.env == {"ALLOWED_DIR": MASK}


def test_assistant_without_nested_assistants_defaults_to_none():
    assistant = Assistant.model_validate(
        {
            "id": "a",
            "name": "a",
            "description": "a",
            "system_prompt": "prompt",
            "project": "demo",
        }
    )

    assert assistant.nested_assistants is None


def test_conversation_export_requests_json():
    service = ConversationService("https://your-codemie-host.example.com", "token")
    service._api = DummyApi({"assistants": [], "history": []})

    result = service.export("conversation-1")

    call = service._api.last_call
    assert call.method == "GET"
    assert call.endpoint == "/v1/conversations/conversation-1/export"
    assert call.params == {"export_format": "json"}
    assert call.wrap is False
    assert result == {"assistants": [], "history": []}
