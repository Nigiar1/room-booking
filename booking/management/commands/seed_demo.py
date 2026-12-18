from datetime import datetime, time, timedelta
from secrets import token_urlsafe

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from booking.models import Equipment, Room
from booking.services import cancel_booking, create_booking


class Command(BaseCommand):
    help = "Создаёт вымышленные данные и локальные тестовые аккаунты."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Команда доступна только при DJANGO_DEBUG=1.")

        credentials = []
        with transaction.atomic():
            admin_user = self._get_account("demo_admin", True, credentials)
            regular_user = self._get_account("demo_user", False, credentials)
            room, _ = Room.objects.get_or_create(
                name="А-101", location="Демонстрационный корпус", defaults={"capacity": 32}
            )
            Room.objects.get_or_create(
                name="А-202", location="Демонстрационный корпус", defaults={"capacity": 18}
            )
            projector, _ = Equipment.objects.get_or_create(
                inventory_number="DEMO-PROJ-001",
                defaults={"name": "Проектор", "category": "Видео", "room": room},
            )
            Equipment.objects.get_or_create(
                inventory_number="DEMO-MIC-001",
                defaults={"name": "Микрофон", "category": "Аудио"},
            )
            Equipment.objects.get_or_create(
                inventory_number="DEMO-CAM-001",
                defaults={
                    "name": "Веб-камера", "category": "Видео",
                    "condition": Equipment.Condition.MAINTENANCE,
                },
            )

            tomorrow = timezone.localdate() + timedelta(days=1)
            start = timezone.make_aware(datetime.combine(tomorrow, time(10)))
            if not room.bookings.filter(responsible=regular_user).exists():
                create_booking(
                    actor=regular_user, room=room, starts_at=start,
                    ends_at=start + timedelta(hours=1),
                )
            if not projector.bookings.filter(responsible=admin_user).exists():
                booking = create_booking(
                    actor=admin_user, equipment=projector,
                    starts_at=start, ends_at=start + timedelta(hours=1),
                )
                cancel_booking(booking_id=booking.pk, actor=admin_user)

        for username, password in credentials:
            self.stdout.write(f"{username}: {password}")
        self.stdout.write(self.style.SUCCESS("Демонстрационные данные готовы."))

    @staticmethod
    def _get_account(username, is_admin, credentials):
        user_model = get_user_model()
        existing = user_model.objects.filter(username=username).first()
        if existing is not None:
            if (
                not existing.is_active
                or existing.is_staff != is_admin
                or existing.is_superuser != is_admin
            ):
                raise CommandError(f"Учётная запись {username} существует с другими правами.")
            return existing

        password = token_urlsafe(18)
        create = user_model.objects.create_superuser if is_admin else user_model.objects.create_user
        user = create(username=username, password=password, email=f"{username}@example.test")
        credentials.append((username, password))
        return user
