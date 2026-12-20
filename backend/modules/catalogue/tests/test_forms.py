from datetime import UTC, datetime

from django.http import QueryDict
from django.test import SimpleTestCase

from backend.modules.catalogue.dto import CategoryData, SortOption
from backend.modules.catalogue.forms import CatalogueFilterForm


CATEGORIES = [CategoryData(1, "Workshops"), CategoryData(2, "Lectures")]


def form_for(query=""):
    return CatalogueFilterForm(QueryDict(query), categories=CATEGORIES)


class CatalogueFilterFormTests(SimpleTestCase):
    def test_empty_query_is_valid_with_defaults(self):
        form = form_for()
        self.assertTrue(form.is_valid(), form.errors)
        criteria = form.to_criteria()
        self.assertEqual(
            (criteria.keywords, criteria.date_from, criteria.date_to, criteria.category_id,
             criteria.organiser, criteria.place, criteria.only_available,
             criteria.sort_by, criteria.page, criteria.page_size),
            (None, None, None, None, None, None, False, SortOption.DATE_ASC, 1, 10),
        )

    def test_all_fields_are_converted(self):
        form = form_for(
            "keywords=+Python++&category=2&organiser=Ann&place=Hall"
            "&only_available=on&sort_by=title_asc&page=3"
        )
        self.assertTrue(form.is_valid(), form.errors)
        criteria = form.to_criteria()
        self.assertEqual(criteria.keywords, "Python")
        self.assertEqual(criteria.category_id, 2)
        self.assertEqual((criteria.organiser, criteria.place), ("Ann", "Hall"))
        self.assertTrue(criteria.only_available)
        self.assertEqual(criteria.sort_by, SortOption.TITLE_ASC)
        self.assertEqual(criteria.page, 3)

    def test_every_sort_option_is_accepted(self):
        for option in SortOption:
            with self.subTest(option=option):
                form = form_for(f"sort_by={option.value}")
                self.assertTrue(form.is_valid())
                self.assertEqual(form.to_criteria().sort_by, option)

    def test_date_range_uses_warsaw_day_boundaries(self):
        # Zima: UTC+1. date_from włącznie, date_to wyłącznie (początek następnego dnia).
        form = form_for("date_from=2030-01-10&date_to=2030-01-12")
        self.assertTrue(form.is_valid())
        criteria = form.to_criteria()
        self.assertEqual(criteria.date_from, datetime(2030, 1, 9, 23, 0, tzinfo=UTC))
        self.assertEqual(criteria.date_to, datetime(2030, 1, 12, 23, 0, tzinfo=UTC))
        self.assertIsNotNone(criteria.date_from.tzinfo)

    def test_same_day_range_covers_that_whole_day(self):
        form = form_for("date_from=2030-07-01&date_to=2030-07-01")
        self.assertTrue(form.is_valid())
        criteria = form.to_criteria()
        # Lato: UTC+2.
        self.assertEqual(criteria.date_from, datetime(2030, 6, 30, 22, 0, tzinfo=UTC))
        self.assertEqual(criteria.date_to, datetime(2030, 7, 1, 22, 0, tzinfo=UTC))

    def test_dst_change_day_has_23_hours(self):
        # 2030-03-31: zmiana czasu na letni w Europe/Warsaw.
        form = form_for("date_from=2030-03-31&date_to=2030-03-31")
        self.assertTrue(form.is_valid())
        criteria = form.to_criteria()
        self.assertEqual(criteria.date_from, datetime(2030, 3, 30, 23, 0, tzinfo=UTC))
        self.assertEqual(criteria.date_to, datetime(2030, 3, 31, 22, 0, tzinfo=UTC))
        self.assertEqual((criteria.date_to.astimezone(UTC) - criteria.date_from.astimezone(UTC)).total_seconds(), 23 * 3600)

    def test_dst_end_day_has_25_hours(self):
        form = form_for("date_to=2030-10-27")
        self.assertTrue(form.is_valid())
        self.assertEqual(form.to_criteria().date_to, datetime(2030, 10, 27, 23, 0, tzinfo=UTC))

    def test_date_from_after_date_to_is_rejected(self):
        form = form_for("date_from=2030-05-02&date_to=2030-05-01")
        self.assertFalse(form.is_valid())
        self.assertIn("date_to", form.errors)

    def test_invalid_values_are_rejected(self):
        cases = {
            "date_from=not-a-date": "date_from",
            "date_to=2030-13-01": "date_to",
            "category=99": "category",
            "category=abc": "category",
            "sort_by=price": "sort_by",
            "page=0": "page",
            "page=-1": "page",
            "page=abc": "page",
            "keywords=" + "x" * 201: "keywords",
        }
        for query, field in cases.items():
            with self.subTest(query=query[:30]):
                form = form_for(query)
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_category_choices_come_from_categories(self):
        choices = form_for().fields["category"].choices
        self.assertEqual(choices, [("", "All categories"), ("1", "Workshops"), ("2", "Lectures")])

    def test_date_inputs_use_html_date_type(self):
        html = str(form_for()["date_from"])
        self.assertIn('type="date"', html)
