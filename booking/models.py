from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class Room(models.Model):
    name = models.CharField("название", max_length=120)
    location = models.CharField("местоположение", max_length=180)
    capacity = models.PositiveIntegerField("вместимость", validators=[MinValueValidator(1)])
    is_active = models.BooleanField("доступна для бронирования", default=True)

    class Meta:
        ordering = ["location", "name"]
        verbose_name = "аудитория"
        verbose_name_plural = "аудитории"
        constraints = [
            models.UniqueConstraint(fields=["location", "name"], name="unique_room_at_location"),
            models.CheckConstraint(condition=Q(capacity__gt=0), name="room_capacity_positive"),
        ]

    def __str__(self):
        return f"{self.name} ({self.location})"


class Equipment(models.Model):
    class Condition(models.TextChoices):
        AVAILABLE = "available", "Исправно"
        MAINTENANCE = "maintenance", "На обслуживании"
        RETIRED = "retired", "Списано"

    inventory_number = models.CharField("инвентарный номер", max_length=50, unique=True)
    name = models.CharField("название", max_length=120)
    category = models.CharField("категория", max_length=80, db_index=True)
    condition = models.CharField(
        "состояние", max_length=16, choices=Condition.choices, default=Condition.AVAILABLE
    )
    room = models.ForeignKey(
        Room, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="equipment", verbose_name="аудитория",
    )

    class Meta:
        ordering = ["name", "inventory_number"]
        verbose_name = "оборудование"
        verbose_name_plural = "оборудование"

    def __str__(self):
        return f"{self.name} ({self.inventory_number})"


class Booking(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Активна"
        CANCELLED = "cancelled", "Отменена"

    responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="bookings", verbose_name="ответственный",
    )
    room = models.ForeignKey(
        Room, on_delete=models.PROTECT, null=True, blank=True,
        related_name="bookings", verbose_name="аудитория",
    )
    equipment = models.ForeignKey(
        Equipment, on_delete=models.PROTECT, null=True, blank=True,
        related_name="bookings", verbose_name="оборудование",
    )
    starts_at = models.DateTimeField("начало")
    ends_at = models.DateTimeField("окончание")
    status = models.CharField("статус", max_length=12, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField("создана", auto_now_add=True)

    class Meta:
        ordering = ["starts_at", "pk"]
        verbose_name = "бронь"
        verbose_name_plural = "бронирования"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(room__isnull=False, equipment__isnull=True)
                    | Q(room__isnull=True, equipment__isnull=False)
                ),
                name="booking_has_one_resource",
            ),
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="booking_end_after_start"),
            models.CheckConstraint(condition=Q(status__in=["active", "cancelled"]), name="booking_valid_status"),
        ]
        indexes = [
            models.Index(fields=["room", "status", "starts_at"]),
            models.Index(fields=["equipment", "status", "starts_at"]),
        ]

    @property
    def resource(self):
        return self.room if self.room_id else self.equipment

    def __str__(self):
        return f"Бронь #{self.pk} — {self.resource}"


class BookingChange(models.Model):
    class Action(models.TextChoices):
        CREATED = "created", "Создание"
        RESCHEDULED = "rescheduled", "Перенос"
        CANCELLED = "cancelled", "Отмена"

    booking = models.ForeignKey(
        Booking, on_delete=models.PROTECT, related_name="changes", verbose_name="бронь"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="кто изменил"
    )
    action = models.CharField("действие", max_length=16, choices=Action.choices)
    status = models.CharField("статус после изменения", max_length=12, choices=Booking.Status.choices)
    starts_at = models.DateTimeField("начало после изменения")
    ends_at = models.DateTimeField("окончание после изменения")
    changed_at = models.DateTimeField("дата изменения", auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "pk"]
        verbose_name = "изменение бронирования"
        verbose_name_plural = "история бронирований"

    def __str__(self):
        return f"#{self.booking_id} — {self.get_action_display()}"
