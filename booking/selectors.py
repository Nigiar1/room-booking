# изменение брони через booking.services
from .models import Booking


def manageable_bookings(user):
    # ограничения управления доступности брони
    bookings = Booking.objects.select_related("room", "equipment", "responsible")
    return bookings if user.is_superuser else bookings.filter(responsible=user)
