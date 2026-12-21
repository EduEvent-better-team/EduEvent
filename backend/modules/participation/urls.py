from django.urls import path

from . import views

app_name = "participation"

urlpatterns = [
    path("events/<int:event_id>/attendance/", views.attendance_list, name="attendance_list"),
    path(
        "events/<int:event_id>/attendance/<int:participant_id>/",
        views.attendance_update,
        name="attendance_update",
    ),
    path("history/", views.history, name="history"),
    path("calendar/", views.calendar, name="calendar"),
    path("calendar/<str:view_type>/", views.calendar, name="calendar_view"),
    path("attendance/", views.attendance_events, name="attendance_events"),
    path("events/<int:event_id>/attendance.csv", views.attendance_csv, name="attendance_csv"),
    path("reports/", views.report_list, name="report_list"),
    path("reports.csv", views.report_csv, name="report_csv"),
]