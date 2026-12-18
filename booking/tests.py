from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Booking, BookingChange, Equipment, Room
from .services import cancel_booking, create_booking, reschedule_booking


class BookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="owner")
        cls.other = get_user_model().objects.create_user(username="other")
        cls.room = Room.objects.create(name="101", location="Главный корпус", capacity=20)
        cls.equipment = Equipment.objects.create(
            name="Проектор", inventory_number="A-1", category="Видео", room=cls.room
        )

    def setUp(self):
        self.start = timezone.now() + timedelta(days=1)
        self.end = self.start + timedelta(hours=1)

    def book_room(self):
        return create_booking(actor=self.user, room=self.room, starts_at=self.start, ends_at=self.end)

    def test_creation_records_history(self):
        booking = self.book_room()
        self.assertEqual(booking.changes.get().action, BookingChange.Action.CREATED)
        self.assertEqual(booking.responsible, self.user)

    def test_overlap_conflicts_but_adjacent_slot_and_other_resource_are_available(self):
        self.book_room()
        with self.assertRaisesMessage(ValidationError, "Ресурс уже забронирован"):
            self.book_room()
        create_booking(
            actor=self.user, room=self.room, starts_at=self.end,
            ends_at=self.end + timedelta(hours=1),
        )
        create_booking(
            actor=self.user, equipment=self.equipment, starts_at=self.start, ends_at=self.end
        )
        self.assertEqual(Booking.objects.count(), 3)

    def test_reschedule_conflict_preserves_booking(self):
        booking = self.book_room()
        create_booking(
            actor=self.other, room=self.room, starts_at=self.end,
            ends_at=self.end + timedelta(hours=1),
        )
        with self.assertRaises(ValidationError):
            reschedule_booking(
                booking_id=booking.pk, actor=self.user, starts_at=self.end,
                ends_at=self.end + timedelta(minutes=30),
            )
        booking.refresh_from_db()
        self.assertEqual(booking.starts_at, self.start)
        self.assertEqual(booking.changes.count(), 1)
        moved = reschedule_booking(
            booking_id=booking.pk, actor=self.user,
            starts_at=self.start - timedelta(minutes=15), ends_at=self.end,
        )
        self.assertEqual(moved.changes.last().action, BookingChange.Action.RESCHEDULED)

    def test_repeated_cancel_records_one_change_and_frees_slot(self):
        booking = self.book_room()
        for _ in range(2):
            cancel_booking(booking_id=booking.pk, actor=self.user)
        self.assertEqual(booking.changes.filter(action=BookingChange.Action.CANCELLED).count(), 1)
        self.assertEqual(self.book_room().status, Booking.Status.ACTIVE)

    def test_other_user_cannot_modify_booking(self):
        booking = self.book_room()
        with self.assertRaises(Booking.DoesNotExist):
            cancel_booking(booking_id=booking.pk, actor=self.other)
        with self.assertRaises(Booking.DoesNotExist):
            reschedule_booking(
                booking_id=booking.pk, actor=self.other, starts_at=self.start, ends_at=self.end
            )

    def test_database_rejects_invalid_interval_or_resource(self):
        for fields in ({"ends_at": self.start}, {"room": None}, {"equipment": self.equipment}):
            values = {
                "responsible": self.user, "room": self.room,
                "starts_at": self.start, "ends_at": self.end,
            }
            values.update(fields)
            with self.subTest(fields=fields), self.assertRaises(IntegrityError), transaction.atomic():
                Booking.objects.create(**values)

    def test_unavailable_equipment_cannot_be_booked(self):
        self.equipment.condition = Equipment.Condition.MAINTENANCE
        self.equipment.save()
        with self.assertRaisesMessage(ValidationError, "Оборудование недоступно"):
            create_booking(
                actor=self.user, equipment=self.equipment, starts_at=self.start, ends_at=self.end
            )

    def test_nonstaff_cannot_open_admin_resource_form(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("admin:booking_room_add"))
        self.assertRedirects(
            response, "/admin/login/?next=/admin/booking/room/add/", fetch_redirect_response=False
        )

    @override_settings(DEBUG=True)
    def test_demo_seed_can_be_run_twice(self):
        call_command("seed_demo", stdout=StringIO())
        count = Booking.objects.count()
        second_run = StringIO()
        call_command("seed_demo", stdout=second_run)
        self.assertEqual(Booking.objects.count(), count)
        self.assertNotIn("demo_admin:", second_run.getvalue())
        demo_admin = get_user_model().objects.get(username="demo_admin")
        self.assertTrue(demo_admin.is_superuser)
        self.assertTrue(demo_admin.password.startswith("pbkdf2_sha256$"))


class ConcurrentBookingTests(TransactionTestCase):
    def test_two_requests_for_same_slot_create_one_booking(self):
        if connection.creation.is_in_memory_db(connection.settings_dict["NAME"]):
            self.skipTest("Укажи ROOM_BOOKING_TEST_DB для проверки блокировок файловой SQLite.")
        room = Room.objects.create(name="201", location="Главный корпус", capacity=20)
        user = get_user_model().objects.create_user(username="owner")
        start = timezone.now() + timedelta(days=1)
        barrier = Barrier(2)

        def book():
            try:
                barrier.wait(timeout=5)
                create_booking(
                    actor=user, room=room, starts_at=start, ends_at=start + timedelta(hours=1)
                )
                return "created"
            except ValidationError as error:
                return error.code
            finally:
                connections.close_all()

        # A file-backed SQLite test database uses the same locking as local runs.
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = [pool.submit(book), pool.submit(book)]
            self.assertCountEqual([future.result(timeout=15) for future in outcomes], [
                "created", "booking_conflict",
            ])
        self.assertEqual(Booking.objects.count(), 1)
