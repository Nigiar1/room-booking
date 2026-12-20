# данные для теста брони
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import Equipment, Room
from .services import create_booking


def future_day(days=3):
    return timezone.localdate() + timedelta(days=days)


def slot(day, start="10:00", end="11:00"):
    return {"date": day.isoformat(), "start_time": start, "end_time": end}


class BaseCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(username="owner", password="pw-owner-123")
        cls.other = User.objects.create_user(username="other", password="pw-other-123")
        cls.admin = User.objects.create_superuser(username="boss", password="pw-boss-123")
        cls.room = Room.objects.create(name="101", location="Корпус А", capacity=30)
        cls.small = Room.objects.create(name="102", location="Корпус А", capacity=10)
        cls.closed = Room.objects.create(name="103", location="Корпус Б", capacity=50, is_active=False)
        cls.projector = Equipment.objects.create(
            inventory_number="P-1", name="Проектор", category="Видео", room=cls.room
        )
        cls.broken = Equipment.objects.create(
            inventory_number="P-2", name="Камера", category="Видео",
            condition=Equipment.Condition.MAINTENANCE,
        )
        cls.day = future_day()

    def book(self, user=None, room=None, day=None, start="10:00", end="11:00"):
        day = day or self.day
        tz = timezone.get_current_timezone()
        s = timezone.make_aware(datetime.combine(day, time.fromisoformat(start)), tz)
        e = timezone.make_aware(datetime.combine(day, time.fromisoformat(end)), tz)
        return create_booking(actor=user or self.user, room=room or self.room, starts_at=s, ends_at=e)
