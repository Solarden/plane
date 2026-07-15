# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.api.serializers import PageCreateSerializer, PageSerializer
from plane.app.permissions import ProjectEntityPermission
from plane.db.models import Page, Project, ProjectMember

from .base import BaseAPIView


class PageListCreateAPIEndpoint(BaseAPIView):
    """Page List and Create Endpoint (API-key / PAT authenticated).

    Pages are project-scoped through the ``ProjectPage`` link. The Yjs
    ``description_binary`` is left null on write; the ``live`` server
    regenerates it from ``description_html`` on the first collaborative edit.
    v1 keeps it lean: no OpenAPI decorators, no webhook/backlink side effects.
    """

    serializer_class = PageSerializer
    model = Page
    permission_classes = [ProjectEntityPermission]

    def get_queryset(self):
        return (
            Page.objects.filter(
                workspace__slug=self.kwargs.get("slug"),
                project_pages__project_id=self.kwargs.get("project_id"),
                project_pages__deleted_at__isnull=True,
            )
            .select_related("workspace", "owned_by")
            .order_by(self.kwargs.get("order_by", "-created_at"))
            .distinct()
        )

    def post(self, request, slug, project_id):
        project = Project.objects.get(pk=project_id, workspace__slug=slug)

        if (
            request.data.get("external_id")
            and request.data.get("external_source")
            and Page.objects.filter(
                workspace__slug=slug,
                project_pages__project_id=project_id,
                project_pages__deleted_at__isnull=True,
                external_source=request.data.get("external_source"),
                external_id=request.data.get("external_id"),
            ).exists()
        ):
            page = Page.objects.filter(
                workspace__slug=slug,
                project_pages__project_id=project_id,
                project_pages__deleted_at__isnull=True,
                external_source=request.data.get("external_source"),
                external_id=request.data.get("external_id"),
            ).first()
            return Response(
                {
                    "error": "Page with the same external id and external source already exists",
                    "id": str(page.id),
                },
                status=status.HTTP_409_CONFLICT,
            )

        serializer = PageCreateSerializer(
            data=request.data,
            context={
                "project_id": project_id,
                "workspace_id": project.workspace_id,
                "owned_by_id": request.user.id,
            },
        )
        if serializer.is_valid():
            serializer.save()
            page = Page.objects.get(pk=serializer.instance.id)
            return Response(PageSerializer(page).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, slug, project_id):
        return self.paginate(
            request=request,
            queryset=self.get_queryset().filter(archived_at__isnull=True),
            on_results=lambda pages: PageSerializer(
                pages, many=True, fields=self.fields, expand=self.expand
            ).data,
        )


class PageDetailAPIEndpoint(BaseAPIView):
    """Page Detail Endpoint (API-key / PAT authenticated)."""

    serializer_class = PageSerializer
    model = Page
    permission_classes = [ProjectEntityPermission]

    def get_queryset(self):
        return (
            Page.objects.filter(
                workspace__slug=self.kwargs.get("slug"),
                project_pages__project_id=self.kwargs.get("project_id"),
                project_pages__deleted_at__isnull=True,
            )
            .select_related("workspace", "owned_by")
            .distinct()
        )

    def get(self, request, slug, project_id, pk):
        page = self.get_queryset().get(pk=pk)
        return Response(
            PageSerializer(page, fields=self.fields, expand=self.expand).data,
            status=status.HTTP_200_OK,
        )

    def patch(self, request, slug, project_id, pk):
        page = self.get_queryset().get(pk=pk)

        if page.is_locked:
            return Response(
                {"error": "Locked page cannot be edited"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            request.data.get("external_id")
            and (page.external_id != request.data.get("external_id"))
            and Page.objects.filter(
                workspace__slug=slug,
                project_pages__project_id=project_id,
                project_pages__deleted_at__isnull=True,
                external_source=request.data.get("external_source", page.external_source),
                external_id=request.data.get("external_id"),
            ).exists()
        ):
            return Response(
                {
                    "error": "Page with the same external id and external source already exists",
                    "id": str(page.id),
                },
                status=status.HTTP_409_CONFLICT,
            )

        serializer = PageCreateSerializer(
            page,
            data=request.data,
            context={
                "project_id": project_id,
                "workspace_id": page.workspace_id,
                "owned_by_id": request.user.id,
            },
            partial=True,
        )
        if serializer.is_valid():
            serializer.save()
            return Response(
                PageSerializer(serializer.instance).data, status=status.HTTP_200_OK
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, slug, project_id, pk):
        page = self.get_queryset().get(pk=pk)
        if page.owned_by_id != request.user.id and (
            not ProjectMember.objects.filter(
                workspace__slug=slug,
                member=request.user,
                role=20,
                project_id=project_id,
                is_active=True,
            ).exists()
        ):
            return Response(
                {"error": "Only admin or the page owner can delete the page"},
                status=status.HTTP_403_FORBIDDEN,
            )
        page.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
