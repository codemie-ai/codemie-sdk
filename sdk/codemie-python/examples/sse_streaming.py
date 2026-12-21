"""Stream assistant and workflow runs over Server-Sent Events, drop, and resume.

Placeholders only: replace the URLs, credentials and ids with your own.
"""

from codemie_sdk import (
    CodeMieClient,
    SseAuthenticationError,
    SseForbiddenError,
    SseNetworkError,
    SseNotFoundError,
    SseStream,
    SseStreamError,
)
from codemie_sdk.models.assistant import AssistantChatRequest

ASSISTANT_ID = "assistant-id"
WORKFLOW_ID = "workflow-id"
CONVERSATION_ID = "conversation-id"


def make_client() -> CodeMieClient:
    return CodeMieClient(
        auth_server_url="https://auth.example.com",
        auth_realm_name="realm",
        codemie_api_domain="https://codemie.example.com/code-assistant-api",
        auth_client_id="client-id",
        auth_client_secret="client-secret",
    )


def print_events(stream: SseStream, stop_after: int | None = None) -> str:
    """Print deltas and typed events; return the text collected so far."""
    text = ""
    for count, event in enumerate(stream, start=1):
        if event.event == "message" and isinstance(event.data, dict):
            # Chat-completion chunk: the answer arrives as deltas.
            for choice in event.data.get("choices", []):
                delta = (choice.get("delta") or {}).get("content") or ""
                text += delta
                print(delta, end="", flush=True)
        else:
            print(f"\n[{event.event}] {event.data}")
        if stop_after is not None and count >= stop_after:
            break  # the caller closes the stream to simulate a drop
    return text


def resume_conversation(client: CodeMieClient, last_event_id: str | None) -> str:
    """Resume a dropped assistant run from the last event seen; return the resumed text."""
    with client.conversations.stream_sse(
        CONVERSATION_ID, last_event_id=last_event_id
    ) as stream:
        text = print_events(stream)
        if stream.ended_by == "nothing_to_replay":
            # Nothing buffered to replay (best effort, same server instance only):
            # read the persisted state instead.
            details = client.conversations.get_conversation(CONVERSATION_ID)
            print(f"\nPersisted conversation: {details}")
        print(f"\nended_by={stream.ended_by} done={stream.done}")
    return text


def run_assistant(client: CodeMieClient) -> None:
    request = AssistantChatRequest(
        text="Say hello in three words", conversation_id=CONVERSATION_ID
    )
    with client.assistants.chat_sse(ASSISTANT_ID, request) as stream:
        text = print_events(stream, stop_after=3)  # deliberate drop after three events
        last_event_id = stream.last_event_id
    # Leaving the block closed the stream. To cancel the run itself, use the existing
    # abort calls (for example client.conversations.stop(...)); closing only disconnects.
    text += resume_conversation(client, last_event_id)
    print(f"\nFinal assistant result: {text}")


def run_workflow(client: CodeMieClient) -> None:
    executions = client.workflows.executions(WORKFLOW_ID)
    with executions.create_sse(user_input="hello") as stream:
        print_events(stream, stop_after=3)  # deliberate drop
        execution_id, last_event_id = stream.execution_id, stream.last_event_id
    if execution_id is None:
        # The drop came before any event carried the execution id: find the run.
        print(f"Recent executions: {executions.list(per_page=3)}")
        return
    with executions.stream_sse(execution_id, last_event_id=last_event_id) as stream:
        print_events(stream)
        if stream.ended_by == "nothing_to_replay":
            print(f"\nPersisted execution: {executions.get(execution_id)}")
        print(f"\nended_by={stream.ended_by} done={stream.done}")
    print(f"\nFinal workflow result: {executions.get(execution_id)}")


def main() -> None:
    client = make_client()
    try:
        run_assistant(client)
        run_workflow(client)
    except SseAuthenticationError:
        print("Refused: sign in again (401)")
    except SseForbiddenError:
        print("Refused: no access to this run (403)")
    except SseNotFoundError:
        print("Refused: assistant, workflow or run not found (404)")
    except SseStreamError as exc:
        print(f"Refused with status {exc.status_code}: {exc}")
    except SseNetworkError as exc:
        print(f"Connection lost or timed out: {exc}; resume with stream.last_event_id")


if __name__ == "__main__":
    main()
