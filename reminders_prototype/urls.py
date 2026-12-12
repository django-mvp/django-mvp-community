"""The reminders pages."""

from django.urls import path

from . import views

app_name = "reminders"

urlpatterns = [
    path("account/reminders/", views.ReminderListView.as_view(), name="list"),
    path("account/reminders/<str:key>/", views.ReminderEditView.as_view(), name="edit"),
    path("account/reminders/<str:key>/preview/", views.ReminderPreviewView.as_view(), name="preview"),
    path("reminders/<str:key>/later/", views.ReminderLaterView.as_view(), name="later"),
]
