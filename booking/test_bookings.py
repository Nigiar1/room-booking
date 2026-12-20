# список личных брони юзера отмена и изменение
from django.urls import reverse
from django.utils import timezone

from .models import Booking
from .test_base import BaseCase, slot



class MyBookingsAccessTests(BaseCase):
    def test_pages_require_login(self):
        for url in (reverse("my_bookings"), reverse("booking_edit", args=[1])):
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), f"{reverse('login')}?next={url}", fetch_redirect_response=False
                )


class PersonalBookingTests(BaseCase):
    def setUp(self):
        self.mine = self.book(user=self.user)
        self.theirs = self.book(user=self.other, room=self.small)
        self.client.force_login(self.user)

    def test_list_shows_only_own_bookings(self):
        response = self.client.get(reverse("my_bookings"))
        self.assertEqual(list(response.context["bookings"]), [self.mine])

    def test_status_filter(self):
        Booking.objects.filter(pk=self.mine.pk).update(status=Booking.Status.CANCELLED)
        url = reverse("my_bookings")
        self.assertEqual(list(self.client.get(url, {"status": "active"}).context["bookings"]), [])
        self.assertEqual(len(self.client.get(url, {"status": "cancelled"}).context["bookings"]), 1)

    def test_cancel_frees_slot(self):
        response = self.client.post(reverse("booking_cancel", args=[self.mine.pk]))
        self.assertRedirects(response, reverse("my_bookings"))
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.status, Booking.Status.CANCELLED)
        self.client.post(reverse("booking_create"), {"resource": f"room:{self.room.pk}", **slot(self.day)})
        self.assertEqual(Booking.objects.filter(room=self.room, status="active").count(), 1)

    def test_cancel_requires_post(self):
        self.assertEqual(self.client.get(reverse("booking_cancel", args=[self.mine.pk])).status_code, 405)

    def test_foreign_booking_is_not_reachable_by_id(self):
        for name in ("booking_cancel", "booking_edit"):
            with self.subTest(name):
                url = reverse(name, args=[self.theirs.pk])
                self.assertEqual(self.client.post(url, slot(self.day, "14:00", "15:00")).status_code, 404)
        self.assertEqual(self.client.get(reverse("booking_edit", args=[self.theirs.pk])).status_code, 404)
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.status, Booking.Status.ACTIVE)
        self.assertEqual(timezone.localtime(self.theirs.starts_at).hour, 10)

    def test_reschedule_success_and_history(self):
        response = self.client.post(reverse("booking_edit", args=[self.mine.pk]), slot(self.day, "12:00", "13:00"))
        self.assertRedirects(response, reverse("my_bookings"))
        self.mine.refresh_from_db()
        self.assertEqual(timezone.localtime(self.mine.starts_at).hour, 12)
        self.assertEqual(self.mine.changes.count(), 2)

    def test_reschedule_rechecks_availability(self):
        self.book(user=self.other, start="12:00", end="13:00")
        response = self.client.post(reverse("booking_edit", args=[self.mine.pk]), slot(self.day, "12:30", "13:30"))
        self.assertContains(response, "Ресурс уже забронирован на это время.")
        self.mine.refresh_from_db()
        self.assertEqual(timezone.localtime(self.mine.starts_at).hour, 10)

    def test_reschedule_into_own_old_interval_is_not_a_conflict(self):
        self.client.post(reverse("booking_edit", args=[self.mine.pk]), slot(self.day, "10:30", "11:30"))
        self.mine.refresh_from_db()
        self.assertEqual(timezone.localtime(self.mine.starts_at).minute, 30)

    def test_cancelled_booking_cannot_be_edited(self):
        self.client.post(reverse("booking_cancel", args=[self.mine.pk]))
        response = self.client.get(reverse("booking_edit", args=[self.mine.pk]), follow=True)
        self.assertContains(response, "только активную бронь")

    def test_admin_sees_and_manages_all(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("my_bookings"), {"scope": "all"})
        self.assertEqual(len(response.context["bookings"]), 2)
        self.client.post(reverse("booking_cancel", args=[self.theirs.pk]))
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.status, Booking.Status.CANCELLED)

    def test_regular_user_cannot_use_scope_all(self):
        response = self.client.get(reverse("my_bookings"), {"scope": "all"})
        self.assertEqual(list(response.context["bookings"]), [self.mine])
