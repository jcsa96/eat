from django.contrib import admin
from django.urls import include, path

from restaurants import views

urlpatterns = [
    path("", views.home, name="home"),
    path("manage/", include("restaurants.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    path("admin/", admin.site.urls),
]
