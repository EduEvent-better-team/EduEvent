from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from backend.modules.events.models import Event

from .models import Registration
from .services import RegistrationService


@login_required
@require_GET
def registration_list(request):
    registrations = (
        Registration.objects.filter(user=request.user)
        .select_related("event", "event__category")
        .order_by("-registered_at", "-pk")
    )
    page = Paginator(registrations, 25).get_page(request.GET.get("page"))
    return render(request, "registrations/registration_list.html", {"page_obj": page})


@login_required
@require_POST
def register(request, event_id):
    service = RegistrationService()
    try:
        registration = service.register_user(event_id, request.user.pk)
    except Event.DoesNotExist as error:
        raise Http404 from error
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        if registration.status == Registration.RegistrationStatus.CONFIRMED:
            messages.success(request, "Your registration is confirmed.")
        else:
            messages.success(request, "Event is full. You were added to the waiting list.")
    return redirect("registrations:registration_list")


@login_required
@require_POST
def cancel(request, registration_id):
    service = RegistrationService()
    try:
        service.cancel_registration(registration_id, request.user.pk)
    except Registration.DoesNotExist as error:
        raise Http404 from error
    except PermissionDenied:
        messages.error(request, "You cannot cancel another user's registration.")
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, "Registration cancelled.")
    return redirect("registrations:registration_list")