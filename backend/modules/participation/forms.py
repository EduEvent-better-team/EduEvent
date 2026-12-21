from django import forms

from .models import Attendance


class AttendanceForm(forms.Form):
    status = forms.ChoiceField(
        choices=Attendance.Status.choices,
        label="Attendance status",
    )