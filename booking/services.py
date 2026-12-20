from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Booking, BookingChange, Equipment


def _check_availability(booking):
    if booking.room_id:
        if not booking.room.is_active:
            raise ValidationError("Аудитория недоступна для бронирования.", code="resource_unavailable")
        resource_filter = {"room_id": booking.room_id}
    else:
        if booking.equipment.condition != Equipment.Condition.AVAILABLE:
            raise ValidationError("Оборудование недоступно для бронирования.", code="resource_unavailable")
        resource_filter = {"equipment_id": booking.equipment_id}

    overlaps = Booking.objects.filter(
        **resource_filter,
        status=Booking.Status.ACTIVE,
        starts_at__lt=booking.ends_at,
        ends_at__gt=booking.starts_at,
    ).exclude(pk=booking.pk)
    if overlaps.exists():
        raise ValidationError("Ресурс уже забронирован на это время.", code="booking_conflict")


def _check_not_in_past(starts_at):
    if starts_at < timezone.now():
        raise ValidationError("Нельзя бронировать на уже прошедшее время.", code="past_start")


def _record_change(booking, actor, action):
    BookingChange.objects.create(
        booking=booking, actor=actor, action=action, status=booking.status,
        starts_at=booking.starts_at, ends_at=booking.ends_at,
    )


def _get_managed_booking(booking_id, actor):
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied
    bookings = Booking.objects.all()
    if not actor.is_superuser:
        bookings = bookings.filter(responsible=actor)
    return bookings.get(pk=booking_id)


@transaction.atomic
def create_booking(*, actor, starts_at, ends_at, room=None, equipment=None, responsible=None):
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied
    responsible = actor if responsible is None else responsible
    if responsible != actor and not actor.is_superuser:
        raise PermissionDenied

    booking = Booking(
        responsible=responsible, room=room, equipment=equipment,
        starts_at=starts_at, ends_at=ends_at,
    )
    booking.full_clean()
    _check_not_in_past(booking.starts_at)
    _check_availability(booking)
    booking.save()
    _record_change(booking, actor, BookingChange.Action.CREATED)
    return booking


@transaction.atomic
def reschedule_booking(*, booking_id, actor, starts_at, ends_at):
    booking = _get_managed_booking(booking_id, actor)
    if booking.status != Booking.Status.ACTIVE:
        raise ValidationError("Перенести можно только активную бронь.", code="inactive_booking")
    booking.starts_at = starts_at
    booking.ends_at = ends_at
    booking.full_clean()
    _check_not_in_past(booking.starts_at)
    _check_availability(booking)
    booking.save(update_fields=["starts_at", "ends_at"])
    _record_change(booking, actor, BookingChange.Action.RESCHEDULED)
    return booking


@transaction.atomic
def cancel_booking(*, booking_id, actor):
    booking = _get_managed_booking(booking_id, actor)
    if booking.status != Booking.Status.CANCELLED:
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status"])
        _record_change(booking, actor, BookingChange.Action.CANCELLED)
    return booking
