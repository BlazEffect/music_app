"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.accounts import views as account_views

from .media import serve_media, serve_published_track

urlpatterns = [
    path("admin/", admin.site.urls),

    path(
        "accounts/",
        include("apps.accounts.urls"),
    ),

    path(
        "users/<str:username>/",
        account_views.profile_view,
        name="user_profile",
    ),

    path(
        "",
        include("apps.core.urls"),
    ),

    path("", include("apps.music.urls")),

    path("", include("apps.playlists.urls")),

    path(
        "studio/",
        include("apps.music.studio.urls"),
    ),
    path(
        "",
        include("apps.player.urls"),
    ),
    path(
        "",
        include("apps.core.notification_urls",),
    ),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        view=serve_media,
        document_root=settings.MEDIA_ROOT,
    )
else:
    urlpatterns += [path("media/<path:media_path>", serve_published_track)]
