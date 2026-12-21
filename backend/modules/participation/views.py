import csv
from io import StringIO
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from backend.modules.events.models import Category, Event

from .forms import AttendanceForm
from .models import Attendance
from .services import (
    AttendanceQuery,
    AttendanceService,
    CalendarQuery,
    ParticipationReportQuery,
    ParticipationHistoryQuery,
    get_attendance_events,
    parse_calendar_date,
)


@login_required
@require_GET
def attendance_list(request, event_id):
    event = get_object_or_404(Event.objects.select_related("category"), pk=event_id)
    entries = AttendanceQuery().get_event_attendance(event.pk, request.user)
    return render(
        request,
        "participation/attendance_list.html",
        {
            "event": event,
            "entries": entries,
            "status_choices": Attendance.Status.choices,
        },
    )


@login_required
@require_POST
def attendance_update(request, event_id, participant_id):
    form = AttendanceForm(request.POST)
    if form.is_valid():
        try:
            AttendanceService().record_attendance(
                event_id=event_id,
                participant_id=participant_id,
                status=form.cleaned_data["status"],
                actor=request.user,
            )
        except Event.DoesNotExist as error:
            raise Http404 from error
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, "Attendance updated.")
    else:
        messages.error(request, "Select a valid attendance status.")
    return redirect("participation:attendance_list", event_id=event_id)


@login_required
@require_GET
def history(request):
    upcoming, past = ParticipationHistoryQuery().get_user_history(request.user.pk)
    return render(
        request,
        "participation/history.html",
        {"upcoming": upcoming, "past": past},
    )


@require_GET
def calendar(request, view_type=None):
    view_type = view_type or "month"
    if view_type not in {"month", "week", "list"}:
        raise Http404("Unknown calendar view.")

    category_id = None
    raw_category_id = request.GET.get("category", "")
    if raw_category_id.isdigit() and Category.objects.filter(pk=int(raw_category_id)).exists():
        category_id = int(raw_category_id)
    my_events = request.GET.get("my_events") in {"1", "true", "on"}
    selected_date = parse_calendar_date(request.GET.get("date"))
    calendar_data = CalendarQuery().get_calendar(
        view_type=view_type,
        selected_date=selected_date,
        category_id=category_id,
        actor=request.user,
        my_events=my_events,
    )

    calendar_path = reverse("participation:calendar_view", kwargs={"view_type": view_type})

    def period_url(target_date):
        query = {"date": target_date.isoformat()}
        if category_id is not None:
            query["category"] = category_id
        if my_events:
            query["my_events"] = "1"
        return f"{calendar_path}?{urlencode(query)}"

    calendar_data["previous_url"] = period_url(calendar_data["previous_date"])
    calendar_data["next_url"] = period_url(calendar_data["next_date"])
    calendar_data["calendar_path"] = calendar_path
    calendar_data["categories"] = Category.objects.all()
    calendar_data["category_id"] = category_id
    calendar_data["my_events"] = my_events
    calendar_data["view_types"] = ("month", "week", "list")
    return render(request, "participation/calendar.html", calendar_data)


@login_required
@require_GET
def attendance_events(request):
    events = get_attendance_events(request.user)
    return render(request, "participation/attendance_events.html", {"events": events})


@login_required
@require_GET
def report_list(request):
    report = ParticipationReportQuery().get_report(request.user)
    return render(request, "participation/reports.html", report)


def _safe_csv_cell(value):
    if value is None:
        return ""
    text = str(value)
    if text.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@")):
        return f"'{text}"
    return text


def _csv_response(rows, filename):
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    for row in rows:
        writer.writerow([_safe_csv_cell(value) for value in row])
    response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
@require_GET
def attendance_csv(request, event_id):
    try:
        entries = AttendanceQuery().get_event_attendance(event_id, request.user)
    except Event.DoesNotExist as error:
        raise Http404 from error

    rows = [("Participant ID", "Participant", "Username", "Attendance status", "Updated at")]
    for entry in entries:
        updated_at = (
            timezone.localtime(entry.updated_at).strftime("%Y-%m-%d %H:%M:%S %Z")
            if entry.updated_at
            else ""
        )
        rows.append(
            (
                entry.participant_id,
                entry.participant_name,
                entry.participant_username,
                entry.status,
                updated_at,
            )
        )
    return _csv_response(rows, f"attendance-{event_id}.csv")


@login_required
@require_GET
def report_csv(request):
    report = ParticipationReportQuery().get_report(request.user)
    rows = [
        (
            "Report type",
            "Event ID",
            "Event",
            "Category",
            "Confirmed registrations",
            "Attended (present + late)",
            "No-shows (absent)",
            "Excused",
            "No-show denominator",
            "No-show rate",
        )
    ]
    for summary in report["event_summaries"]:
        rows.append(
            (
                "Event",
                summary.event_id,
                summary.event_title,
                summary.category_name,
                summary.registered_count,
                summary.attended_count,
                summary.no_show_count,
                summary.excused_count,
                summary.recorded_response_count,
                f"{summary.no_show_rate:.2%}",
            )
        )
    for summary in report["category_summaries"]:
        rows.append(
            (
                "Category",
                "",
                summary.event_title,
                summary.category_name,
                summary.registered_count,
                summary.attended_count,
                summary.no_show_count,
                summary.excused_count,
                summary.recorded_response_count,
                f"{summary.no_show_rate:.2%}",
            )
        )
    return _csv_response(rows, "participation-report.csv")