from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from core import views
from core.urls import project_patterns, user_patterns

urlpatterns = [
    path("", views.projects, name="home"),
    path("admin/", admin.site.urls),
    path("users/", include((user_patterns, "users"))),
    path("projects/", include((project_patterns, "projects"))),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
