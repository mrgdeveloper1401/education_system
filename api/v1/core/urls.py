from django.urls import path
from rest_framework import routers

from . import views

app_name = "v1_api_core"

router = routers.SimpleRouter()

router.register('refer_config', views.ReferConfigViewSet, basename='refer_config')
router.register("site_map", views.SitemapViewSet, basename="sitemap")
router.register(
    "course_site_information",
    views.CourseSiteInformationViewSet,
    basename="course-site-information",
)

urlpatterns = [
    path("headers", views.test_headers, name="headers"),
] + router.urls
