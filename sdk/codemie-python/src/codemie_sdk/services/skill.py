"""Skill service implementation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import quote

from ..exceptions import ApiError
from ..models.skill import (
    SkillAttachRequest,
    SkillBulkAttachRequest,
    SkillBundlePreviewResponse,
    SkillCategory,
    SkillCompanionFileMetadata,
    SkillCompanionFilePayload,
    SkillConfigResponse,
    SkillCreateRequest,
    SkillDetailResponse,
    SkillEventItem,
    SkillEventRequest,
    SkillImportRequest,
    SkillListPaginatedResponse,
    SkillListResponse,
    SkillStatsItem,
    SkillUpdateRequest,
    SkillVersion,
    SkillVersionSummary,
    SingleSkillStatsResponse,
)
from ..utils.http import ApiRequestHandler, TokenSource
from ..utils.payload import without_none

T = TypeVar("T")


class SkillService:
    """Service for managing CodeMie skills."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the skill service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates. Default: True
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    # Core CRUD Operations

    def list(
        self,
        page: int = 0,
        per_page: int = 12,
        filters: dict[str, Any] | None = None,
    ) -> SkillListPaginatedResponse:
        """List skills with pagination.

        Args:
            page: Page number (0-based)
            per_page: Number of items per page
            filters: Optional filters for skills

        Returns:
            Paginated list of skills
        """
        params = {
            "page": page,
            "per_page": per_page,
        }
        if filters:
            params["filters"] = json.dumps(filters)
        return self._api.get("/v1/skills", SkillListPaginatedResponse, params=params)

    def get(self, skill_id: str) -> SkillDetailResponse:
        """Get skill by ID.

        Args:
            skill_id: Skill identifier

        Returns:
            Full skill details
        """
        return self._api.get(f"/v1/skills/{skill_id}", SkillDetailResponse)

    def create(self, request: SkillCreateRequest) -> SkillDetailResponse:
        """Create a new skill.

        Args:
            request: Skill creation request

        Returns:
            Created skill details
        """
        return self._api.post(
            "/v1/skills",
            SkillDetailResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def update(self, skill_id: str, request: SkillUpdateRequest) -> SkillDetailResponse:
        """Update an existing skill.

        Args:
            skill_id: Skill identifier
            request: Skill update request

        Returns:
            Updated skill details
        """
        return self._api.put(
            f"/v1/skills/{skill_id}",
            SkillDetailResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def delete(self, skill_id: str) -> dict:
        """Delete a skill.

        Args:
            skill_id: Skill identifier

        Returns:
            Deletion confirmation
        """
        return self._api.delete(f"/v1/skills/{skill_id}", dict)

    # Companion (bundle) files

    def list_companion_files(self, skill_id: str) -> list[SkillCompanionFileMetadata]:
        """List the metadata of a skill's bundled companion files.

        Args:
            skill_id: Skill identifier

        Returns:
            Companion file metadata (path, mime type, encoding, size), without content
        """
        return self._api.get(
            f"/v1/skills/{skill_id}/companion-files",
            list[SkillCompanionFileMetadata],
        )

    def get_companion_file(self, skill_id: str, path: str) -> SkillCompanionFilePayload:
        """Get one companion file of a skill, with its content, by its relative path.

        Args:
            skill_id: Skill identifier
            path: Relative companion file path, e.g. ``references/guide.md``

        Returns:
            The companion file including its stored content
        """
        return self._api.get(
            f"/v1/skills/{skill_id}/companion-files/content",
            SkillCompanionFilePayload,
            params={"path": path},
        )

    # Version History

    def list_versions(
        self, skill_id: str, page: int = 0, per_page: int | None = None
    ) -> list[SkillVersionSummary]:
        """List one page of a skill's versions, newest first.

        Requires edit access to the skill, as all version routes do.

        One call returns one page (20 versions by default, at most 100) with no
        total. To read the whole history, request page 0, 1, ... with an explicit
        per_page until fewer than per_page items come back.

        Args:
            skill_id: Skill identifier
            page: Page number (0-based)
            per_page: Number of items per page; the server default when omitted

        Returns:
            Version number, time, author and change note of each version

        Raises:
            ApiError: If the response carries no list of versions
        """
        params = without_none({"page": page, "per_page": per_page})
        response = self._api.get(
            f"/v1/skills/{quote(skill_id, safe='')}/versions",
            dict,
            params=params,
            wrap_response=False,
        )
        versions = response.get("versions") if isinstance(response, dict) else None
        if not isinstance(versions, list):
            raise ApiError("Skill version list response has no 'versions' list")
        return [SkillVersionSummary.model_validate(item) for item in versions]

    def get_version(self, skill_id: str, version_number: int) -> SkillVersion:
        """Get the content of one version of a skill.

        Requires edit access to the skill, as all version routes do.

        The result can differ from compare_versions() for the same version: this
        call disables unavailable MCP links and fills unresolved_requirements.

        Args:
            skill_id: Skill identifier
            version_number: Version number

        Returns:
            The skill content as it was in that version

        Raises:
            ApiError: If the response is empty
        """
        version = self._api.get(
            f"/v1/skills/{quote(skill_id, safe='')}/versions/{version_number}",
            SkillVersion,
            wrap_response=False,
        )
        return self._require_reply(version)

    def compare_versions(self, skill_id: str, v1: int, v2: int) -> dict[str, Any]:
        """Compare two versions of a skill.

        Requires edit access to the skill, as all version routes do.

        Args:
            skill_id: Skill identifier
            v1: First version number
            v2: Second version number

        Returns:
            Dict with `version1`, `version2` and their `differences`

        Raises:
            ApiError: If the response is empty
        """
        comparison = self._api.get(
            f"/v1/skills/{quote(skill_id, safe='')}/versions/{v1}/compare/{v2}",
            dict,
            wrap_response=False,
        )
        return self._require_reply(comparison)

    def get_version_companion_file(
        self, skill_id: str, version_number: int, path: str
    ) -> SkillCompanionFilePayload:
        """Get one companion file, with its content, as it was in a version.

        Requires edit access to the skill, as all version routes do.

        Args:
            skill_id: Skill identifier
            version_number: Version number
            path: Relative companion file path, e.g. ``references/guide.md``

        Returns:
            The companion file including its content in that version

        Raises:
            ApiError: If the response is empty
        """
        file = self._api.get(
            f"/v1/skills/{quote(skill_id, safe='')}/versions/{version_number}/companion-files/content",
            SkillCompanionFilePayload,
            params={"path": path},
            wrap_response=False,
        )
        return self._require_reply(file)

    @staticmethod
    def _require_reply(reply: T) -> T:
        """Refuse an empty 2xx reply, which would otherwise read as no data."""
        if not reply:
            raise ApiError("Skill version response is empty")
        return reply

    # Import/Export Operations

    def import_skill(self, request: SkillImportRequest) -> SkillDetailResponse:
        """Import skill from .md file content.

        Args:
            request: Skill import request with file content

        Returns:
            Imported skill details
        """
        return self._api.post(
            "/v1/skills/import",
            SkillDetailResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def import_bundle_preview(
        self, file_path: str | Path, filename: str | None = None
    ) -> SkillBundlePreviewResponse:
        """Unpack a skill bundle zip (SKILL.md plus bundled files) for preview.

        Nothing is stored. To import the bundle, pass the returned name,
        description, content and companion_files to create(). Check
        bundle_warning first: when set, it names the bundled files an
        assistant workspace would not receive.

        Args:
            file_path: Path to the zip archive
            filename: Name sent for the upload; defaults to the file's name

        Returns:
            Parsed skill fields and companion files
        """
        path = Path(file_path)
        with path.open("rb") as archive:
            return self._api.post_multipart(
                "/v1/skills/import-bundle-preview",
                SkillBundlePreviewResponse,
                files=[
                    (
                        "file",
                        (filename or path.name, archive, "application/zip"),
                    )
                ],
                wrap_response=False,
            )

    def export(self, skill_id: str) -> str:
        """Export skill.

        Args:
            skill_id: Skill identifier

        Returns:
            Exported skill markdown content
        """
        # Export returns raw markdown content, not JSON
        response = self._api.get(
            f"/v1/skills/{skill_id}/export", None, wrap_response=False
        )
        return response.text

    # Assistant Integration

    def attach_to_assistant(self, assistant_id: str, skill_id: str) -> dict:
        """Attach skill to an assistant.

        Args:
            assistant_id: Assistant identifier
            skill_id: Skill identifier

        Returns:
            Attachment confirmation
        """
        request = SkillAttachRequest(skill_id=skill_id)
        return self._api.post(
            f"/v1/assistants/{assistant_id}/skills",
            dict,
            json_data=request.model_dump(),
        )

    def detach_from_assistant(self, assistant_id: str, skill_id: str) -> dict:
        """Detach skill from an assistant.

        Args:
            assistant_id: Assistant identifier
            skill_id: Skill identifier

        Returns:
            Detachment confirmation
        """
        return self._api.delete(
            f"/v1/assistants/{assistant_id}/skills/{skill_id}", dict
        )

    def get_assistant_skills(self, assistant_id: str) -> list[SkillListResponse]:
        """Get all skills attached to an assistant.

        Args:
            assistant_id: Assistant identifier

        Returns:
            List of skills attached to the assistant
        """
        return self._api.get(
            f"/v1/assistants/{assistant_id}/skills",
            list[SkillListResponse],
        )

    def bulk_attach_to_assistants(
        self, skill_id: str, assistant_ids: list[str]
    ) -> dict:
        """Bulk attach skill to multiple assistants.

        Args:
            skill_id: Skill identifier
            assistant_ids: List of assistant identifiers

        Returns:
            Bulk attachment confirmation
        """
        request = SkillBulkAttachRequest(assistant_ids=assistant_ids)
        return self._api.post(
            f"/v1/skills/{skill_id}/assistants/bulk-attach",
            dict,
            json_data=request.model_dump(),
        )

    def get_skill_assistants(self, skill_id: str) -> list[dict]:
        """Get all assistants using this skill.

        Args:
            skill_id: Skill identifier

        Returns:
            List of assistants using the skill
        """
        return self._api.get(f"/v1/skills/{skill_id}/assistants", list[dict])

    # Marketplace Operations

    def publish(
        self,
        skill_id: str,
        categories: list[str] | None = None,
    ) -> dict:
        """Publish skill to marketplace.

        Args:
            skill_id: Skill identifier
            categories: Optional list of category IDs

        Returns:
            Publication confirmation
        """
        body = {}
        if categories:
            body["categories"] = categories
        return self._api.post(
            f"/v1/skills/{skill_id}/marketplace/publish",
            dict,
            json_data=body if body else None,
        )

    def unpublish(self, skill_id: str) -> dict:
        """Unpublish skill from marketplace.

        Args:
            skill_id: Skill identifier

        Returns:
            Unpublication confirmation
        """
        return self._api.post(f"/v1/skills/{skill_id}/marketplace/unpublish", dict)

    # Utility Methods

    def list_categories(self) -> list[SkillCategory]:
        """Get list of available skill categories.

        Returns:
            List of skill categories
        """
        return self._api.get("/v1/skills/categories", list[SkillCategory])

    def get_users(self) -> list[dict]:
        """Get skill users.

        Returns:
            List of users with access to skills
        """
        return self._api.get("/v1/skills/users", list[dict])

    # Reactions

    def react(self, skill_id: str, reaction: str) -> dict:
        """React to a skill.

        Args:
            skill_id: Skill identifier
            reaction: Reaction type (e.g., "like", "dislike")

        Returns:
            Reaction confirmation
        """
        return self._api.post(
            f"/v1/skills/{skill_id}/reactions",
            dict,
            json_data={"reaction": reaction},
        )

    def remove_reactions(self, skill_id: str) -> dict:
        """Remove reactions from a skill.

        Args:
            skill_id: Skill identifier

        Returns:
            Removal confirmation
        """
        return self._api.delete(f"/v1/skills/{skill_id}/reactions", dict)

    # Statistics / Event Log

    def record_event(self, request: SkillEventRequest) -> dict:
        """Record a skill lifecycle event.

        Args:
            request: Skill event request

        Returns:
            Confirmation dict
        """
        return self._api.post(
            "/v1/skills/events",
            dict,
            json_data=request.model_dump(exclude_none=True),
        )

    def get_events(
        self,
        from_: str | None = None,
        to: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SkillEventItem]:
        """Get raw skill event log.

        Args:
            from_: ISO datetime lower bound (inclusive)
            to: ISO datetime upper bound (inclusive)
            limit: Maximum number of results
            offset: Pagination offset

        Returns:
            List of skill event items
        """
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if from_ is not None:
            params["from"] = from_
        if to is not None:
            params["to"] = to
        return self._api.get("/v1/skills/events", list[SkillEventItem], params=params)

    def get_events_stats(
        self,
        from_: str | None = None,
        to: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SkillStatsItem]:
        """Get per-skill aggregated install/removal counts.

        Args:
            from_: ISO datetime lower bound (inclusive)
            to: ISO datetime upper bound (inclusive)
            limit: Maximum number of results
            offset: Pagination offset

        Returns:
            List of skill stats items
        """
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if from_ is not None:
            params["from"] = from_
        if to is not None:
            params["to"] = to
        return self._api.get(
            "/v1/skills/events/stats", list[SkillStatsItem], params=params
        )

    def get_skill_stats(self, slug: str) -> SingleSkillStatsResponse:
        """Get aggregated stats for a single skill.

        Args:
            slug: Skill slug identifier

        Returns:
            Single skill stats
        """
        return self._api.get(
            f"/v1/skills/events/{slug}/stats", SingleSkillStatsResponse
        )

    def get_config(self) -> SkillConfigResponse:
        """Get effective skill content-length and bundle-seed limits.

        Returns:
            Skill config with max_content_length, min_content_length and the
            bundle_seed_max_* ceilings applied when skill files are placed in a workspace
        """
        return self._api.get("/v1/skills/config", SkillConfigResponse)

    def generate_instructions(
        self,
        description: str,
        existing_instructions: str | None = None,
        skill_name: str | None = None,
        llm_model: str | None = None,
    ) -> dict:
        """Generate skill instructions from a description with AI.

        Args:
            description: User description of what the skill should do
            existing_instructions: Existing instructions to refine (optional)
            skill_name: Skill name for context (optional)
            llm_model: LLM model to use; platform default when omitted

        Returns:
            Dict with generated `instructions` and generation `metadata`
        """
        return self._api.post(
            "/v1/skills/instructions/generate",
            dict,
            json_data={
                "description": description,
                "existing_instructions": existing_instructions,
                "skill_name": skill_name,
                "llm_model": llm_model,
            },
            wrap_response=False,
        )

    def generate(
        self,
        text: str,
        include_tools: bool = True,
        llm_model: str | None = None,
    ) -> dict:
        """Generate skill details (name, description, instructions, ...) from a text with AI.

        Nothing is created: the result is a draft to review.

        Args:
            text: Description of the desired skill
            include_tools: Whether to suggest toolkits
            llm_model: LLM model to use; platform default when omitted

        Returns:
            Dict with the generated skill details
        """
        return self._api.post(
            "/v1/skills/generate",
            dict,
            json_data=without_none(
                {"text": text, "include_tools": include_tools, "llm_model": llm_model}
            ),
            wrap_response=False,
        )

    def refine(
        self,
        name: str | None = None,
        description: str | None = None,
        instructions: str | None = None,
        categories: list[str] | None = None,
        toolkits: list[dict] | None = None,
        refine_prompt: str | None = None,
        llm_model: str | None = None,
    ) -> dict:
        """Ask AI for recommendations to improve a skill draft.

        Args:
            name: Current skill name
            description: Current skill description
            instructions: Current skill instructions
            categories: Current skill categories
            toolkits: Current skill toolkits
            refine_prompt: Custom refinement instructions
            llm_model: LLM model to use; platform default when omitted

        Returns:
            Dict with the recommendations
        """
        return self._api.post(
            "/v1/skills/refine",
            dict,
            json_data=without_none(
                {
                    "name": name,
                    "description": description,
                    "instructions": instructions,
                    "categories": categories,
                    "toolkits": toolkits,
                    "refine_prompt": refine_prompt,
                    "llm_model": llm_model,
                }
            ),
            wrap_response=False,
        )
