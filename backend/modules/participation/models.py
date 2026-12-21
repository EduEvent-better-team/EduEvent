from django.conf import settings
from django.db import models


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    event = models.ForeignKey(
        "events.Event", on_delete=models.CASCADE, related_name="attendance_records"
    )
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    status = models.CharField(max_length=10, choices=Status.choices)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event_id", "participant_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "participant"], name="participation_event_user_uniq"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["present", "absent", "late", "excused"]),
                name="participation_status_valid",
            ),
        ]

    def __str__(self):
        return f"Attendance for event {self.event_id}, participant {self.participant_id}: {self.status}"