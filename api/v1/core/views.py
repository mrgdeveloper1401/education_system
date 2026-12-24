from django.http import JsonResponse
from rest_framework import viewsets, permissions, mixins

from base.utils.pagination import CommonPagination
from . import serializers
from apps.core_app.models import SitemapEntry, CourseSiteInformation, ReferConfig


class SitemapViewSet(viewsets.ModelViewSet):
    queryset = SitemapEntry.objects.only(
        "slug_text",
        "last_modified",
        "changefreq",
        "priority",
    )
    serializer_class = serializers.SiteMapSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            self.permission_classes = (permissions.IsAdminUser,)
        return super().get_permissions()


class CourseSiteInformationViewSet(viewsets.ModelViewSet):
    serializer_class = serializers.CourseSiteInformationSerializer
    queryset = CourseSiteInformation.objects.defer(
        "is_deleted", "deleted_at", "updated_at", "created_at"
    )

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            self.permission_classes = (permissions.IsAdminUser,)
        return super().get_permissions()


def test_headers(request):
    return JsonResponse(dict(request.headers))


class ReferConfigViewSet(viewsets.GenericViewSet, mixins.ListModelMixin, mixins.CreateModelMixin):
    serializer_class = serializers.ReferConfigSerializer
    queryset = ReferConfig.objects.order_by("-id")
    pagination_class = CommonPagination
