from django.contrib import admin
from django.urls import include, path

from restaurants import views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("recommend/", views.recommend, name="recommend"),
    path("healthz/", views.healthz, name="healthz"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("i/", views.enter_code, name="enter_code"),
    path("i/<str:token>/", views.invite, name="invite"),
    path("manage/", include("restaurants.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    path("admin/", admin.site.urls),
]
