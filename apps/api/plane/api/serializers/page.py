# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from .base import BaseSerializer
from plane.db.models import Page, ProjectPage
from plane.utils.content_validator import validate_html_content


class PageCreateSerializer(BaseSerializer):
    """
    Write serializer for pages (create + partial update).

    On create it makes the Page (workspace derived from the project, owner from
    the API-key user) and the ProjectPage link. `description_binary` (the Yjs
    collaborative doc) is intentionally left null — the `live` server
    regenerates it from `description_html` on the first collaborative edit.
    PATCH reuses this serializer via the default ModelSerializer.update().
    """

    class Meta:
        model = Page
        fields = [
            "name",
            "description_html",
            "access",
            "color",
            "external_source",
            "external_id",
        ]
        read_only_fields = [
            "id",
            "workspace",
            "owned_by",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "deleted_at",
        ]

    def validate_description_html(self, value):
        """Sanitize incoming HTML — stored-XSS guard on a write endpoint."""
        if not value:
            return value
        is_valid, error_message, sanitized_html = validate_html_content(value)
        if not is_valid:
            raise serializers.ValidationError(error_message)
        return sanitized_html if sanitized_html is not None else value

    def create(self, validated_data):
        project_id = self.context["project_id"]
        workspace_id = self.context["workspace_id"]
        owned_by_id = self.context["owned_by_id"]

        page = Page.objects.create(
            **validated_data,
            owned_by_id=owned_by_id,
            workspace_id=workspace_id,
        )
        ProjectPage.objects.create(
            workspace_id=workspace_id,
            project_id=project_id,
            page_id=page.id,
            created_by_id=page.created_by_id,
            updated_by_id=page.updated_by_id,
        )
        return page


class PageSerializer(BaseSerializer):
    """Read serializer for pages. Omits the binary Yjs blob (not JSON-safe)."""

    class Meta:
        model = Page
        fields = [
            "id",
            "name",
            "description_html",
            "description_stripped",
            "access",
            "color",
            "owned_by",
            "workspace",
            "parent",
            "is_locked",
            "archived_at",
            "external_source",
            "external_id",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "workspace",
            "owned_by",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        ]
