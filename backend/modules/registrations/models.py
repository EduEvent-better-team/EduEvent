from django.conf import settings
from django.db import models


class Registration(models.Model):
    class RegistrationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        WAITING = "waiting", "Waiting"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    event = models.ForeignKey(
        "events.Event", on_delete=models.PROTECT, related_name="registrations"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="registrations"
    )
    status = models.CharField(
        max_length=12, choices=RegistrationStatus.choices, default=RegistrationStatus.PENDING
    )
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registered_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["pending", "waiting", "confirmed", "cancelled"]
                ),
                name="registration_valid_status",
            ),
            models.UniqueConstraint(
                fields=["event", "user"],
                condition=models.Q(status__in=["pending", "waiting", "confirmed"]),
                name="unique_active_registration",
            ),
        ]
        indexes = [
            models.Index(
                fields=["event", "status", "registered_at"],
                name="registration_event_fifo",
            ),
        ]

    def __str__(self):
        return f"Registration #{self.pk} (event={self.event_id}, user={self.user_id}, {self.status})"