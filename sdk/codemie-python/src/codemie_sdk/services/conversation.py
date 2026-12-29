"""Conversation service implementation."""

from __future__ import annotations

import json
from collections.abc import Iterator

import requests

from ..models.conversation import (
    AdminConversationListResponse,
    Conversation,
    ConversationDetails,
    ConversationCreateRequest,
    ConversationFinishBulkRequest,
    ConversationFinishBulkResponse,
    ConversationFinishResponse,
    UpdateConversationRequest,
    ConversationFolder,
    UpdateConversationFolderRequest,
    UpdateHistoryByIndexRequest,
    UpsertHistoryRequest,
    UpsertHistoryResponse,
    BaseResponse,
    ConversationShareRequest,
    ConversationShareResponse,
    SharedConversationResponse,
    FeedbackCreateRequest,
    FeedbackCreateResponse,
    FeedbackDeleteRequest,
    FeedbackEntry,
    ConversationDecisionRequest,
    ConversationFeedEvent,
    ConversationMessageRequest,
    ConversationStateItem,
)
from ..models.assistant import AssistantChatRequest
from ..streaming import DEFAULT_READ_TIMEOUT, SseStream, open_sse_stream, sse_headers
from ..utils import ApiRequestHandler, TokenSource


class ConversationService:
    """Service for managing user conversations."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the conversation service.

        Args:
            api_domain: Base URL for the API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def list(self, is_finished: bool | None = None) -> list[Conversation]:
        """Get list of all conversations for the current user.

        Args:
            is_finished: Optional filter narrowing the list to finished (True)
                or unfinished (False) conversations only. Maps to the
                ``isFinished`` query parameter.

        Returns:
            List of all conversations for the current user.
        """
        params = {"isFinished": is_finished} if is_finished is not None else None
        return self._api.get("/v1/conversations", list[Conversation], params=params)

    def list_by_assistant_id(self, assistant_id: str) -> list[Conversation]:
        """Get list of all conversations for the current user that include the specified assistant.

        Args:
            assistant_id: Assistant ID

        Returns:
            List of conversations for the specified assistant.
        """
        return [
            conv
            for conv in self._api.get("/v1/conversations", list[Conversation])
            if assistant_id in conv.assistant_ids
        ]

    def get_conversation(self, conversation_id: str) -> ConversationDetails:
        """Get details for a specific conversation by its ID.

        Args:
            conversation_id: Conversation ID

        Returns:
            Conversation details
        """
        return self._api.get(
            f"/v1/conversations/{conversation_id}",
            ConversationDetails,
        )

    def create(self, request: ConversationCreateRequest) -> dict:
        """Create a new conversation.

        Args:
            request: Conversation creation request

        Returns:
            Created conversation details
        """
        return self._api.post(
            "/v1/conversations",
            dict,
            json_data=request.model_dump(exclude_none=True, by_alias=True),
        )

    def chat(
        self,
        conversation_id: str,
        request: AssistantChatRequest,
        headers: dict[str, str] | None = None,
    ) -> requests.Response | ConversationDetails:
        """Send a chat message to a conversation.

        This method is used for workflow chat mode where the workflow_id is set
        as the initial_assistant_id when creating the conversation.

        Args:
            conversation_id: Conversation ID to send message to
            request: Chat request details
            headers: Optional additional HTTP headers (e.g., X-* for MCP propagation)

        Returns:
            ConversationDetails with updated history or streaming response
        """
        response = self._api.put(
            f"/v1/conversations/{conversation_id}",
            ConversationDetails,
            json_data=request.model_dump(exclude_none=True, by_alias=True),
            stream=request.stream,
            extra_headers=headers,
        )
        return response

    def export(self, conversation_id: str) -> dict:
        """Export a conversation as JSON.

        Calls GET /v1/conversations/{conversation_id}/export?export_format=json.

        Args:
            conversation_id: Conversation ID

        Returns:
            Exported conversation: ``assistants`` that took part in it, ``history``,
            ``very_first_msg_at`` and ``very_last_msg_at``
        """
        return self._api.get(
            f"/v1/conversations/{conversation_id}/export",
            dict,
            params={"export_format": "json"},
            wrap_response=False,
        )

    def delete(self, conversation_id: str) -> dict:
        """Delete a specific conversation by its ID.

        Args:
            conversation_id: Conversation ID to delete

        Returns:
            Deletion confirmation
        """
        return self._api.delete(
            f"/v1/conversations/{conversation_id}",
            dict,
        )

    def update(
        self, conversation_id: str, request: UpdateConversationRequest
    ) -> ConversationDetails:
        """Update an existing conversation.

        Args:
            conversation_id: Conversation ID to update
            request: Update request with fields to modify

        Returns:
            Updated conversation details
        """
        return self._api.put(
            f"/v1/conversations/{conversation_id}",
            ConversationDetails,
            json_data=request.model_dump(exclude_none=True),
        )

    def delete_all(self) -> BaseResponse:
        """Delete all conversations for the current user.

        Returns:
            Deletion confirmation
        """
        return self._api.delete("/v1/conversations", BaseResponse)

    def get_files(self, conversation_id: str) -> list:
        """Get list of files attached to a conversation.

        Args:
            conversation_id: Conversation ID

        Returns:
            List of file names
        """
        response = self._api.get(
            f"/v1/conversations/{conversation_id}/files",
            dict,
            wrap_response=False,
        )
        # API returns list directly, not wrapped in 'data' field

        return response

    # Folder management methods

    def list_folders(self) -> list[ConversationFolder]:
        """Get list of all conversation folders for the current user.

        Returns:
            List of conversation folders
        """
        return self._api.get("/v1/conversations/folders/list", list[ConversationFolder])

    def create_folder(self, request: UpdateConversationFolderRequest) -> BaseResponse:
        """Create a new conversation folder.

        Args:
            request: Folder creation request with name

        Returns:
            Creation confirmation
        """
        return self._api.post(
            "/v1/conversations/folder",
            BaseResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def update_folder(
        self, folder: str, request: UpdateConversationFolderRequest
    ) -> BaseResponse:
        """Rename an existing conversation folder.

        Args:
            folder: Current folder name
            request: Update request with new name

        Returns:
            Update confirmation
        """
        return self._api.put(
            f"/v1/conversations/folder/{folder}",
            BaseResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def delete_folder(
        self, folder: str, remove_conversations: bool = False
    ) -> BaseResponse:
        """Delete a conversation folder.

        Args:
            folder: Folder name to delete
            remove_conversations: Whether to also delete conversations in the folder

        Returns:
            Deletion confirmation
        """
        endpoint = f"/v1/conversations/folder/{folder}"
        if remove_conversations:
            endpoint += "?remove_conversations=true"
        else:
            endpoint += "?remove_conversations=false"

        return self._api.delete(endpoint, BaseResponse)

    # History management methods

    def upsert_history(
        self,
        conversation_id: str,
        request: UpsertHistoryRequest,
        headers: dict[str, str] | None = None,
    ) -> UpsertHistoryResponse:
        """Create or update conversation with history (idempotent upsert).

        If conversation doesn't exist, creates it with custom ID and provided history.
        If conversation exists, appends only NEW messages not already present.

        Args:
            conversation_id: Conversation ID (will be created if doesn't exist)
            request: History upsert request with messages
            headers: Optional additional HTTP headers (e.g., X-CodeMie-Client)

        Returns:
            Upsert response with metadata about operation
        """
        return self._api.put(
            f"/v1/conversations/{conversation_id}/history",
            UpsertHistoryResponse,
            json_data=request.model_dump(mode="json", exclude_none=True),
            extra_headers=headers,
        )

    def delete_history(self, conversation_id: str) -> ConversationDetails:
        """Clear all history from a conversation.

        Args:
            conversation_id: Conversation ID

        Returns:
            Updated conversation details with empty history
        """
        return self._api.delete(
            f"/v1/conversations/{conversation_id}/history",
            ConversationDetails,
        )

    def delete_history_by_index(
        self, conversation_id: str, history_index: int
    ) -> ConversationDetails:
        """Remove a specific history item by index.

        Args:
            conversation_id: Conversation ID
            history_index: Index of history item to delete

        Returns:
            Updated conversation details
        """
        return self._api.delete(
            f"/v1/conversations/{conversation_id}/history/{history_index}",
            ConversationDetails,
        )

    def update_history_by_index(
        self, conversation_id: str, request: UpdateHistoryByIndexRequest
    ) -> ConversationDetails:
        """Update an Assistant response in conversation history by index.

        Args:
            conversation_id: Conversation ID
            request: Update request with message index and new message content

        Returns:
            Updated conversation details
        """
        return self._api.put(
            f"/v1/conversations/{conversation_id}/history/{request.messageIndex}",
            ConversationDetails,
            json_data=request.model_dump(exclude_none=True),
        )

    def share_conversation(self, chat_id: str) -> ConversationShareResponse:
        """Create a share link for a conversation.

        Args:
            chat_id: Conversation ID to share

        Returns:
            Share response with token and metadata
        """
        request = ConversationShareRequest(chat_id=chat_id)
        return self._api.post(
            "/v1/share/conversations",
            ConversationShareResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def get_shared_conversation(self, token: str) -> SharedConversationResponse:
        """Get a shared conversation using its share token.

        Args:
            token: Share token

        Returns:
            Shared conversation details including history
        """
        return self._api.get(
            f"/v1/share/conversations/{token}",
            SharedConversationResponse,
        )

    # Feedback management methods

    def create_feedback(self, request: FeedbackCreateRequest) -> FeedbackCreateResponse:
        """Submit like/dislike feedback on an assistant message.

        Args:
            request: Feedback creation request. ``response`` is required by the
                backend contract -- see ``FeedbackCreateRequest`` docstring.

        Returns:
            FeedbackCreateResponse with the id of the stored feedback entry
        """
        return self._api.post(
            "/v1/feedback",
            FeedbackCreateResponse,
            json_data=request.model_dump(by_alias=True, exclude_none=True),
        )

    def list_feedback(self) -> list[FeedbackEntry]:
        """List feedback entries visible to the current user.

        An admin gets every entry; any other user gets only the entries on
        their own conversations.

        Returns:
            List of feedback entries
        """
        return self._api.get("/v1/feedback", list[FeedbackEntry])

    def get_feedback(self, document_id: str) -> FeedbackEntry:
        """Get a feedback entry by id.

        Args:
            document_id: Id of the feedback entry

        Returns:
            The feedback entry

        Raises:
            requests.HTTPError: 404 when the entry does not exist or belongs
                to another user's conversation and the caller is not an admin
        """
        return self._api.get(f"/v1/feedback/{document_id}", FeedbackEntry)

    def delete_feedback(self, request: FeedbackDeleteRequest) -> BaseResponse:
        """Delete a previously submitted feedback entry.

        Args:
            request: Feedback deletion request

        Returns:
            BaseResponse confirmation message
        """
        return self._api.delete(
            "/v1/feedback",
            BaseResponse,
            json_data=request.model_dump(by_alias=True, exclude_none=True),
        )

    # Conversation finishing

    def finish(self, conversation_id: str) -> ConversationFinishResponse:
        """Mark a conversation as finished (owner-only).

        Not idempotent: a repeat call on an already-finished conversation
        raises HTTP 409 rather than returning success again.

        Args:
            conversation_id: Conversation ID to finish

        Returns:
            ConversationFinishResponse with the conversation ID and timestamp
        """
        return self._api.post(
            f"/v1/conversations/{conversation_id}/finish",
            ConversationFinishResponse,
        )

    def finish_bulk(
        self, conversation_ids: list[str]
    ) -> ConversationFinishBulkResponse:
        """Finish multiple conversations in one request (admin-only).

        Idempotent per ID: already-finished IDs are reported with
        already_finished=True instead of erroring. Unknown IDs are reported
        with error="not_found".

        Args:
            conversation_ids: List of conversation IDs to finish (1-500)

        Returns:
            ConversationFinishBulkResponse with per-ID results
        """
        request = ConversationFinishBulkRequest(conversation_ids=conversation_ids)
        return self._api.post(
            "/v1/admin/conversations/finish-bulk",
            ConversationFinishBulkResponse,
            json_data=request.model_dump(by_alias=True),
        )

    def list_admin(
        self,
        is_finished: bool | None = None,
        started_after: str | None = None,
        project: str | None = None,
        page: int = 0,
        per_page: int = 20,
    ) -> AdminConversationListResponse:
        """Paginated, cross-user conversation list for admin/scheduler use (admin-only).

        Args:
            is_finished: Optional filter (maps to ``isFinished``)
            started_after: Optional ISO datetime lower bound (maps to ``startedAt``)
            project: Optional project ID to scope the listing to one application
            page: Page number (0-based)
            per_page: Number of items per page (maps to ``perPage``)

        Returns:
            AdminConversationListResponse with items and pagination metadata
        """
        params: dict = {"page": page, "perPage": per_page}
        if is_finished is not None:
            params["isFinished"] = is_finished
        if started_after is not None:
            params["startedAt"] = started_after
        if project is not None:
            params["project"] = project

        return self._api.get(
            "/v1/admin/conversations",
            AdminConversationListResponse,
            params=params,
            wrap_response=False,
        )

    # Conversation feed: send, state, stop, decisions and the events stream

    def send_message(
        self, conversation_id: str, request: ConversationMessageRequest
    ) -> requests.Response:
        """Send a message to a conversation and stream the generation it starts.

        Calls POST /v1/conversations/{conversation_id}/messages, the one send route for
        every assistant kind. The conversation comes from the path, so
        ``request.conversation_id`` is not sent. The server refuses a send while a turn
        runs in the conversation with HTTP 409 (``details.reason`` ``turn_running``).

        Args:
            conversation_id: Conversation ID to send to
            request: Message text and chat options, plus the assistant to address

        Returns:
            The streaming requests.Response: NDJSON generation lines, one JSON object
            each, the last with ``last`` set. Read it with ``iter_lines`` and close it.
        """
        return self._api.post(
            f"/v1/conversations/{conversation_id}/messages",
            requests.Response,
            json_data=request.model_dump(
                exclude_none=True, by_alias=True, exclude={"conversation_id"}
            ),
            stream=True,
        )

    def get_state(self, conversation_id: str) -> ConversationStateItem:
        """Get the conversation's current state.

        Calls GET /v1/conversations/{conversation_id}/state: the same
        ``conversation_state`` item the events stream sends.

        Args:
            conversation_id: Conversation ID

        Returns:
            ConversationStateItem with ``state.reply`` and ``state.can_stop``
        """
        return self._api.get(
            f"/v1/conversations/{conversation_id}/state",
            ConversationStateItem,
            wrap_response=False,
        )

    def stop(self, conversation_id: str) -> BaseResponse:
        """Stop whoever is answering in the conversation.

        Calls POST /v1/conversations/{conversation_id}/stop. Nothing running is not an
        error.

        Args:
            conversation_id: Conversation ID

        Returns:
            BaseResponse confirmation message
        """
        return self._api.post(
            f"/v1/conversations/{conversation_id}/stop",
            BaseResponse,
        )

    def decide(
        self, conversation_id: str, request: ConversationDecisionRequest
    ) -> requests.Response:
        """Allow or deny one pending decision of the conversation.

        Calls POST /v1/conversations/{conversation_id}/decisions. The server answers
        HTTP 409 when the item is no longer pending or a turn runs in the conversation,
        and 404 for an item of another conversation.

        Args:
            conversation_id: Conversation ID
            request: The pending item's ID and the action

        Returns:
            The streaming requests.Response: NDJSON lines, first the ack (its
            ``context.decision`` is the item after the decision), then the lines of
            the turn the decision continues. Read it with ``iter_lines`` and close it.
        """
        return self._api.post(
            f"/v1/conversations/{conversation_id}/decisions",
            requests.Response,
            json_data=request.model_dump(),
            stream=True,
        )

    def events(
        self,
        conversation_id: str,
        cursor: str | None = None,
        last_event_id: str | None = None,
        timeout: float | tuple[float, float] | None = None,
    ) -> Iterator[ConversationFeedEvent]:
        """Open the conversation's events stream.

        Calls GET /v1/conversations/{conversation_id}/events (Server-Sent Events). The
        request is sent before this method returns, so an error status raises here:
        422 for a malformed cursor or one of another conversation, 503 while the live
        feed is down. Without a cursor the first item is ``conversation_state``. The
        server keeps the stream open (with a keep-alive comment per idle heartbeat), so
        stop iterating when done; the connection closes when the iteration ends.

        Args:
            conversation_id: Conversation ID
            cursor: Resume after this event id (the ``cursor`` query parameter)
            last_event_id: Resume after this event id (the ``Last-Event-ID`` header);
                the server uses it over ``cursor`` when both are set
            timeout: Seconds to wait for the server, as for ``requests``

        Returns:
            An iterator over the stream's events, as ConversationFeedEvent
        """
        params = {"cursor": cursor} if cursor is not None else None
        headers = {"Accept": "text/event-stream"}
        if last_event_id is not None:
            headers["Last-Event-ID"] = last_event_id
        response = self._api.request(
            "GET",
            f"/v1/conversations/{conversation_id}/events",
            requests.Response,
            params=params,
            extra_headers=headers,
            stream=True,
            timeout=timeout,
        )
        return _iter_sse_events(response)

    def stream_sse(
        self,
        conversation_id: str,
        last_event_id: str | None = None,
        timeout: float | tuple[float, float] | None = DEFAULT_READ_TIMEOUT,
    ) -> SseStream:
        """Resume the SSE stream of a conversation run.

        Calls GET /v1/conversations/{conversation_id}/stream. The request is sent before
        this method returns, so a refusal raises here.

        Args:
            conversation_id: Conversation ID
            last_event_id: Resume after this event id (the ``Last-Event-ID`` header)
            timeout: Seconds to wait for the server, as for ``requests``; None waits forever

        Returns:
            The stream of events
        """
        return open_sse_stream(
            self._api,
            "GET",
            f"/v1/conversations/{conversation_id}/stream",
            params={"stream_format": "sse"},
            extra_headers=sse_headers(last_event_id),
            timeout=timeout,
        )


def _iter_sse_events(response: requests.Response) -> Iterator[ConversationFeedEvent]:
    """Parse a Server-Sent Events body into one ConversationFeedEvent per block."""
    try:
        fields: dict[str, str] = {}
        data_lines: list[str] = []
        for line in response.iter_lines(decode_unicode=True):
            if line:
                name, _, value = line.partition(":")
                value = value[1:] if value.startswith(" ") else value
                if name == "data":
                    data_lines.append(value)
                elif name == "" and "comment" not in fields:
                    fields["comment"] = value
                elif name in ("event", "id", "retry"):
                    fields[name] = value
                continue
            if not fields and not data_lines:
                continue
            yield _feed_event(fields, data_lines)
            fields, data_lines = {}, []
        if fields or data_lines:
            yield _feed_event(fields, data_lines)
    finally:
        response.close()


def _feed_event(fields: dict[str, str], data_lines: list[str]) -> ConversationFeedEvent:
    raw = "\n".join(data_lines) if data_lines else None
    try:
        data = json.loads(raw) if raw is not None else None
    except ValueError:
        data = raw
    retry = fields.get("retry")
    return ConversationFeedEvent(
        event=fields.get("event"),
        id=fields.get("id"),
        data=data,
        comment=fields.get("comment"),
        retry=int(retry) if retry and retry.isdigit() else None,
    )
