# проверка брони и чек двойной брони
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Booking, Equipment, Room
from .services import create_booking


def slot(day, start="10:00", end="11:00"):
    return {"date": day.isoformat(), "start_time": start, "end_time": end}


class CreateBookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(username="owner", password="pw-owner-123")
        cls.other = User.objects.create_user(username="other", password="pw-other-123")
        cls.admin = User.objects.create_superuser(username="boss", password="pw-boss-123")
        cls.room = Room.objects.create(name="101", location="Корпус А", capacity=30)
        cls.closed = Room.objects.create(name="103", location="Корпус Б", capacity=50, is_active=False)
        cls.projector = Equipment.objects.create(
            inventory_number="P-1", name="Проектор", category="Видео"
        )
        cls.broken = Equipment.objects.create(
            inventory_number="P-2", name="Камера", category="Видео",
            condition=Equipment.Condition.MAINTENANCE,
        )
        cls.day = timezone.localdate() + timedelta(days=3)

    def setUp(self):
        self.client.force_login(self.user)

    def post(self, **extra):
        data = {"resource": f"room:{self.room.pk}", **slot(self.day), **extra}
        return self.client.post(reverse("booking_create"), data)

    def existing(self, start="10:00", end="11:00"):
        tz = timezone.get_current_timezone()
        make = lambda t: timezone.make_aware(
            datetime.combine(self.day, time.fromisoformat(t)), tz
        )
        return create_booking(
            actor=self.other, room=self.room, starts_at=make(start), ends_at=make(end)
        )

    def test_login_required(self):
        self.client.logout()
        url = reverse("booking_create")
        self.assertRedirects(
            self.client.get(url), f"{reverse('login')}?next={url}", fetch_redirect_response=False
        )

    def test_create_saves_booking(self):
        response = self.post()
        self.assertRedirects(response, reverse("booking_create"))
        booking = Booking.objects.get()
        self.assertEqual((booking.room, booking.responsible), (self.room, self.user))
        self.assertEqual(booking.changes.count(), 1)

    def test_success_message_is_shown(self):
        self.assertContains(self.post(), "", status_code=302)
        self.assertContains(self.client.get(reverse("booking_create")), "Бронирование создано.")

    def test_overlap_is_rejected_on_server(self):
        self.existing()
        cases = [("10:30", "11:30"), ("09:30", "10:30"), ("10:15", "10:45"), ("09:00", "12:00")]
        for start, end in cases:
            with self.subTest(start=start, end=end):
                response = self.post(start_time=start, end_time=end)
                self.assertContains(response, "Ресурс уже забронирован на это время.")
        self.assertEqual(Booking.objects.count(), 1)

    def test_adjacent_slot_and_other_resource_are_allowed(self):
        self.existing()
        self.post(start_time="11:00", end_time="12:00")
        self.post(resource=f"equipment:{self.projector.pk}")
        self.assertEqual(Booking.objects.count(), 3)

    def test_cancelled_booking_does_not_block(self):
        booking = self.existing()
        Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.CANCELLED)
        self.post()
        self.assertEqual(Booking.objects.filter(status="active").count(), 1)

    def test_unavailable_resources_cannot_be_booked(self):
        for resource in (f"room:{self.closed.pk}", f"equipment:{self.broken.pk}"):
            with self.subTest(resource=resource):
                self.assertEqual(self.post(resource=resource).status_code, 200)
        self.assertEqual(Booking.objects.count(), 0)

    def test_validation_messages(self):
        cases = {
            "end before start": (dict(start_time="12:00", end_time="11:00"), "позже времени начала"),
            "equal times": (dict(start_time="12:00", end_time="12:00"), "позже времени начала"),
            "past": (dict(date=(timezone.localdate() - timedelta(days=1)).isoformat()), "прошедшее время"),
            "bad date": (dict(date="31.02.2026"), "Введите правильную дату"),
            "empty date": (dict(date=""), "Обязательное поле"),
            "empty start": (dict(start_time=""), "Обязательное поле"),
            "empty end": (dict(end_time=""), "Обязательное поле"),
            "empty resource": (dict(resource=""), "Обязательное поле"),
            "unknown resource": (dict(resource="room:99999"), "корректный вариант"),
        }
        for name, (extra, message) in cases.items():
            with self.subTest(name):
                self.assertContains(self.post(**extra), message)
        self.assertEqual(Booking.objects.count(), 0)

    def test_regular_user_cannot_assign_someone_else(self):
        self.post(responsible=self.other.pk)
        self.assertEqual(Booking.objects.get().responsible, self.user)

    def test_admin_can_assign_responsible(self):
        self.client.force_login(self.admin)
        self.post(responsible=self.other.pk)
        self.assertEqual(Booking.objects.get().responsible, self.other)

    def test_service_itself_rejects_overlap_and_past(self):
        # проверка брони в бэке
        self.existing()
        with self.assertRaisesMessage(ValidationError, "Ресурс уже забронирован"):
            self.existing()
        yesterday = timezone.now() - timedelta(days=1)
        with self.assertRaisesMessage(ValidationError, "прошедшее время"):
            create_booking(
                actor=self.user, room=self.room, starts_at=yesterday,
                ends_at=yesterday + timedelta(hours=1),
            )
