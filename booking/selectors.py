# изменение брони через booking.services
from datetime import datetime, time, timedelta

from django.utils import timezone

from .models import Booking, Equipment, Room


def day_bounds(day):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min), tz)
    return start, end

def manageable_bookings(user):
    # ограничения управления доступности брони
    bookings = Booking.objects.select_related("room", "equipment", "responsible")
    return bookings if user.is_superuser else bookings.filter(responsible=user)

def search_resources(
    *, kind="", query="", min_capacity=None, category="",
    only_available=False, starts_at=None, ends_at=None,
):
    # возврат инфы по фильтрам
    rooms = Room.objects.prefetch_related("equipment")
    equipment = Equipment.objects.select_related("room")

    if kind == "room":
        equipment = equipment.none()
    elif kind == "equipment":
        rooms = rooms.none()

    if min_capacity:
        rooms = rooms.filter(capacity__gte=min_capacity)
        equipment = equipment.none()
    if category:
        # у аудитории обородование
        # у оборудования категории
        rooms = rooms.filter(equipment__category=category).distinct()
        equipment = equipment.filter(category=category)

    if starts_at and ends_at:
        only_available = True
        busy = Booking.objects.filter(
            status=Booking.Status.ACTIVE, starts_at__lt=ends_at, ends_at__gt=starts_at
        )
        rooms = rooms.exclude(pk__in=busy.filter(room__isnull=False).values("room_id"))
        equipment = equipment.exclude(
            pk__in=busy.filter(equipment__isnull=False).values("equipment_id")
        )
    if only_available:
        rooms = rooms.filter(is_active=True)
        equipment = equipment.filter(condition=Equipment.Condition.AVAILABLE)

    rooms, equipment = list(rooms), list(equipment)
    if query:
        needle = query.casefold()
        rooms = [r for r in rooms if needle in f"{r.name} {r.location}".casefold()]
        equipment = [
            e for e in equipment
            if needle in f"{e.name} {e.inventory_number} {e.category}".casefold()
        ]
    return rooms, equipment

def week_schedule(resource, week_start):
    # возврат инфы по броням на неделю
    range_start, _ = day_bounds(week_start)
    _, range_end = day_bounds(week_start + timedelta(days=6))
    owner = {"room": resource} if isinstance(resource, Room) else {"equipment": resource}
    bookings = list(
        Booking.objects.filter(
            **owner, status=Booking.Status.ACTIVE,
            starts_at__lt=range_end, ends_at__gt=range_start,
        ).select_related("responsible").order_by("starts_at")
    )
    days = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        day_start, day_end = day_bounds(day)
        days.append({
            "date": day,
            "bookings": [b for b in bookings if b.starts_at < day_end and b.ends_at > day_start],
        })
    return days
