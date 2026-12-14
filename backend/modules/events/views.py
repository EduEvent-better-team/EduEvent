from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models.deletion import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import services
from .forms import CategoryForm, EventForm
from .models import Category, Event


@login_required
@permission_required("events.view_event", raise_exception=True)
@require_GET
def event_list(request):
    events = Event.objects.filter(organizer=request.user).select_related("category")
    page = Paginator(events, 25).get_page(request.GET.get("page"))
    return render(request, "events/event_list.html", {"page_obj": page})


@login_required
@permission_required("events.view_event", raise_exception=True)
@require_GET
def event_detail(request, event_id):
    event = get_object_or_404(Event, pk=event_id, organizer=request.user)
    return render(request, "events/event_detail.html", {"event": event})


@login_required
@permission_required("events.add_event", raise_exception=True)
@require_http_methods(["GET", "POST"])
def event_create(request):
    form = EventForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            event = services.create_event(request.user, form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Event created as a draft.")
            return redirect("events:event_detail", event_id=event.pk)
    return render(request, "events/event_form.html", {"form": form})


@login_required
@permission_required("events.change_event", raise_exception=True)
@require_http_methods(["GET", "POST"])
def event_edit(request, event_id):
    event = get_object_or_404(Event, pk=event_id, organizer=request.user)
    if event.status == Event.Status.CANCELLED:
        messages.error(request, "Cancelled events cannot be edited.")
        return redirect("events:event_detail", event_id=event.pk)
    form = EventForm(request.POST if request.method == "POST" else None, instance=event)
    if request.method == "POST" and form.is_valid():
        try:
            services.update_event(request.user, event.pk, form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Event updated.")
            return redirect("events:event_detail", event_id=event.pk)
    return render(request, "events/event_form.html", {"form": form, "event": event})


@login_required
@permission_required("events.publish_event", raise_exception=True)
@require_POST
def event_publish(request, event_id):
    try:
        services.publish_event(request.user, event_id)
    except Event.DoesNotExist as error:
        raise Http404 from error
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, "Event published.")
    return redirect("events:event_detail", event_id=event_id)


@login_required
@permission_required("events.cancel_event", raise_exception=True)
@require_POST
def event_cancel(request, event_id):
    try:
        services.cancel_event(request.user, event_id)
    except Event.DoesNotExist as error:
        raise Http404 from error
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, "Event cancelled.")
    return redirect("events:event_detail", event_id=event_id)


@login_required
@permission_required("events.view_category", raise_exception=True)
@require_GET
def category_list(request):
    page = Paginator(Category.objects.all(), 25).get_page(request.GET.get("page"))
    return render(request, "events/category_list.html", {"page_obj": page})


@login_required
@permission_required("events.add_category", raise_exception=True)
@require_http_methods(["GET", "POST"])
def category_create(request):
    form = CategoryForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            services.create_category(request.user, form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Category created.")
            return redirect("events:category_list")
    return render(request, "events/category_form.html", {"form": form})


@login_required
@permission_required("events.change_category", raise_exception=True)
@require_http_methods(["GET", "POST"])
def category_edit(request, category_id):
    category = get_object_or_404(Category, pk=category_id)
    form = CategoryForm(request.POST if request.method == "POST" else None, instance=category)
    if request.method == "POST" and form.is_valid():
        try:
            services.update_category(request.user, category_id, form.cleaned_data)
        except Category.DoesNotExist as error:
            raise Http404 from error
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Category updated.")
            return redirect("events:category_list")
    return render(request, "events/category_form.html", {"form": form, "category": category})


@login_required
@permission_required("events.delete_category", raise_exception=True)
@require_POST
def category_delete(request, category_id):
    try:
        services.delete_category(request.user, category_id)
    except Category.DoesNotExist as error:
        raise Http404 from error
    except ProtectedError:
        messages.error(request, "A category used by an event cannot be deleted.")
    else:
        messages.success(request, "Category deleted.")
    return redirect("events:category_list")


@login_required
@require_GET
def notification_list(request):
    notifications = services.notification_history(request.user)
    page = Paginator(notifications, 25).get_page(request.GET.get("page"))
    return render(request, "events/notification_list.html", {"page_obj": page})


@login_required
@require_POST
def notification_read(request, notification_id):
    notification = get_object_or_404(services.notification_history(request.user), pk=notification_id)
    services.notification_history(request.user).filter(pk=notification.pk, read_at=None).update(
        read_at=timezone.now()
    )
    return redirect("events:notification_list")
