from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BookingForm, RegisterForm, RescheduleForm
from .models import Booking, Equipment, Room
from .selectors import manageable_bookings
from .services import cancel_booking, create_booking, reschedule_booking


def register_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Регистрация прошла успешно!")
            return redirect("home")
    else:
        form = RegisterForm()

    return render(request, "booking/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, "Вы успешно вошли!")
            return redirect("home")
    else:
        form = AuthenticationForm(request)

    return render(request, "booking/login.html", {"form": form})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "Вы вышли из аккаунта.")
    return redirect("login")


@login_required
def rooms_view(request):
    rooms = Room.objects.filter(is_active=True)

    return render(request, "booking/rooms.html", {
        "rooms": rooms
    })


@login_required
def equipment_view(request):
    equipment = Equipment.objects.select_related("room").all()

    return render(request, "booking/equipment.html", {
        "equipment": equipment
    })


def home_view(request):
    return render(request, "booking/home.html")


# бронь

def _show_service_errors(form, error):
    for message in error.messages:
        form.add_error(None, message)


@login_required
def booking_create_view(request):
    if request.method == "POST":
        form = BookingForm(request.POST, user=request.user)
        if form.is_valid():
            data = form.cleaned_data
            resource = data["resource"]
            try:
                create_booking(
                    actor=request.user,
                    room=resource if isinstance(resource, Room) else None,
                    equipment=resource if isinstance(resource, Equipment) else None,
                    starts_at=data["starts_at"], ends_at=data["ends_at"],
                    responsible=data.get("responsible"),
                )
            except ValidationError as error:
                _show_service_errors(form, error)
            else:
                messages.success(request, "Бронирование создано.")
                return redirect("my_bookings")
    else:
        form = BookingForm(user=request.user)

    return render(request, "booking/booking_form.html", {
        "form": form, "title": "Новое бронирование", "submit_label": "Забронировать",
    })


@login_required
def my_bookings_view(request):
    scope = "all" if request.user.is_superuser and request.GET.get("scope") == "all" else "mine"
    status = request.GET.get("status", "")

    bookings = Booking.objects.select_related("room", "equipment", "responsible")
    if scope == "mine":
        bookings = bookings.filter(responsible=request.user)
    if status in Booking.Status.values:
        bookings = bookings.filter(status=status)

    return render(request, "booking/my_bookings.html", {
        "bookings": bookings.order_by("-starts_at", "-pk"),
        "scope": scope, "status": status, "now": timezone.now(),
    })


@login_required
def booking_edit_view(request, pk):
    booking = get_object_or_404(manageable_bookings(request.user), pk=pk)
    if booking.status != Booking.Status.ACTIVE:
        messages.error(request, "Перенести можно только активную бронь.")
        return redirect("my_bookings")

    if request.method == "POST":
        form = RescheduleForm(request.POST)
        if form.is_valid():
            try:
                reschedule_booking(
                    booking_id=booking.pk, actor=request.user,
                    starts_at=form.cleaned_data["starts_at"], ends_at=form.cleaned_data["ends_at"],
                )
            except Booking.DoesNotExist:
                raise Http404
            except ValidationError as error:
                _show_service_errors(form, error)
            else:
                messages.success(request, "Время бронирования изменено.")
                return redirect("my_bookings")
    else:
        start, end = timezone.localtime(booking.starts_at), timezone.localtime(booking.ends_at)
        form = RescheduleForm(initial={
            "date": start.date(), "start_time": start.time(), "end_time": end.time(),
        })

    return render(request, "booking/booking_form.html", {
        "form": form, "booking": booking, "title": f"Изменение брони #{booking.pk}",
        "submit_label": "Сохранить",
    })


@login_required
@require_POST
def booking_cancel_view(request, pk):
    try:
        cancel_booking(booking_id=pk, actor=request.user)
    except Booking.DoesNotExist:
        # Чужая или несуществующая бронь выглядят одинаково.
        raise Http404
    messages.success(request, "Бронирование отменено, ресурс свободен.")
    return redirect("my_bookings")
