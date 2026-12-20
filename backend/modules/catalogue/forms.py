from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django import forms

from .dto import CatalogueCriteria, SortOption


CATALOGUE_TIMEZONE = ZoneInfo("Europe/Warsaw")
PAGE_SIZE = 10


def start_of_day(day):
    """Midnight of the given calendar day in Europe/Warsaw, as an aware datetime."""
    return datetime.combine(day, time.min, tzinfo=CATALOGUE_TIMEZONE)


class CatalogueFilterForm(forms.Form):
    keywords = forms.CharField(
        required=False, max_length=200, strip=True,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Title, description or presenter"}),
    )
    date_from = forms.DateField(
        required=False, label="From",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    date_to = forms.DateField(
        required=False, label="To",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    category = forms.ChoiceField(required=False)
    organiser = forms.CharField(required=False, max_length=200, strip=True)
    place = forms.CharField(required=False, max_length=200, strip=True)
    only_available = forms.BooleanField(required=False, label="Only events with free seats")
    sort_by = forms.ChoiceField(required=False, label="Sort by", choices=SortOption.choices())
    page = forms.IntegerField(required=False, min_value=1, widget=forms.HiddenInput)

    def __init__(self, *args, categories=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = [("", "All categories")] + [
            (str(c.id), c.name) for c in categories
        ]
        for name in ("date_from", "date_to", "organiser", "place"):
            self.fields[name].widget.attrs["class"] = "form-control"

    def clean_category(self):
        # Nieznana kategoria jest odrzucana już przez ChoiceField.
        value = self.cleaned_data["category"]
        return int(value) if value else None

    def clean_sort_by(self):
        value = self.cleaned_data["sort_by"]
        return SortOption(value) if value else SortOption.DATE_ASC

    def clean_page(self):
        return self.cleaned_data["page"] or 1

    def clean(self):
        cleaned = super().clean()
        date_from, date_to = cleaned.get("date_from"), cleaned.get("date_to")
        if date_from and date_to and date_from > date_to:
            self.add_error("date_to", "The end date must not be earlier than the start date.")
        return cleaned

    def to_criteria(self) -> CatalogueCriteria:
        """Requires is_valid(). Dates become [start of date_from, start of day after date_to)."""
        data = self.cleaned_data
        date_from, date_to = data.get("date_from"), data.get("date_to")
        return CatalogueCriteria(
            keywords=data.get("keywords") or None,
            date_from=start_of_day(date_from) if date_from else None,
            date_to=start_of_day(date_to + timedelta(days=1)) if date_to else None,
            category_id=data.get("category"),
            organiser=data.get("organiser") or None,
            place=data.get("place") or None,
            only_available=bool(data.get("only_available")),
            sort_by=data.get("sort_by") or SortOption.DATE_ASC,
            page=data.get("page") or 1,
            page_size=PAGE_SIZE,
        )
