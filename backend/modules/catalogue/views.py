from django.conf import settings
from django.http import Http404, QueryDict
from django.shortcuts import render, resolve_url
from django.urls import NoReverseMatch, reverse
from django.views import View

from . import providers
from .forms import CatalogueFilterForm


class CatalogueListView(View):
    """Sequence diagram "Filter events". Public, GET only."""

    http_method_names = ["get", "head", "options"]
    template_name = "catalogue/list.html"

    def get(self, request):
        service = providers.get_catalogue_service()
        categories = service.list_categories()
        form = CatalogueFilterForm(request.GET, categories=categories)
        page = service.search_events(form.to_criteria()) if form.is_valid() else None
        return render(request, self.template_name, {"form": form, "page": page})


class EventDetailView(View):
    """Sequence diagram "View event details". Public, GET only."""

    http_method_names = ["get", "head", "options"]
    template_name = "catalogue/detail.html"

    def get(self, request, event_id):
        service = providers.get_catalogue_service()
        details = service.get_event_details(event_id)
        if details is None:
            raise Http404("Event not available")
        signed_in = providers.get_user_context().is_authenticated(request)
        return render(request, self.template_name, {
            "event": details,
            "signed_in": signed_in,
            "register_url": self._register_url(event_id) if signed_in else None,
            "login_url": self._login_url(request),
        })

    @staticmethod
    def _register_url(event_id):
        # Przycisk rejestracji tylko, gdy C3 jest dostępny i ma swój adres URL.
        if not providers.registrations_available():
            return None
        try:
            return reverse("registrations:register", args=[event_id])
        except NoReverseMatch:
            return None

    @staticmethod
    def _login_url(request):
        query = QueryDict(mutable=True)
        query["next"] = request.get_full_path()
        return f"{resolve_url(settings.LOGIN_URL)}?{query.urlencode(safe='/')}"
