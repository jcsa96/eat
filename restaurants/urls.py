from django.urls import path

from . import views

app_name = "manage"

urlpatterns = [
    path("", views.manage_list, name="list"),
    path("add/", views.manage_add, name="add"),
    path("<int:pk>/", views.manage_rate, name="rate"),
    path("<int:pk>/delete/", views.manage_delete, name="delete"),
    path("lookup/", views.manage_lookup, name="lookup"),
    path("import/", views.manage_import, name="import"),
    path("import/one/", views.manage_import_one, name="import_one"),
    path("suggestions/", views.manage_suggestions, name="suggestions"),
    path("suggestions/<int:pk>/<str:action>/", views.manage_suggestion_action, name="suggestion_action"),
    path("invites/", views.manage_invites, name="invites"),
    path("invites/<int:pk>/<str:action>/", views.manage_invite_action, name="invite_action"),
    path("invites/devices/<int:pk>/remove/", views.manage_device_remove, name="device_remove"),
]
