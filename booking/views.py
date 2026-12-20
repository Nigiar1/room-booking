from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    BookingForm, RegisterForm, RescheduleForm, ResourceFilterForm, StatsPeriodForm,
)
from .models import Booking, Equipment, Room
from .selectors import booking_stats, manageable_bookings, search_resources, week_schedule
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
    rooms = Room.objects.filter(is_active=True).prefetch_related("equipment")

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


# поиск ресурсов

@login_required
def resources_view(request):
    # каталог аудиторий и оборудования
    bound = bool(request.GET)
    form = ResourceFilterForm(request.GET) if bound else ResourceFilterForm()
    rooms, equipment, prefill = [], [], ""

    if not bound:
        rooms, equipment = search_resources()
    elif form.is_valid():
        data = form.cleaned_data
        rooms, equipment = search_resources(
            kind=data["kind"], query=data["q"], min_capacity=data["min_capacity"],
            category=data["category"], only_available=data["only_available"],
            starts_at=data.get("starts_at"), ends_at=data.get("ends_at"),
        )
        if data.get("starts_at"):
            prefill = urlencode({
                "date": data["date"].isoformat(),
                "start_time": data["start_time"].strftime("%H:%M"),
                "end_time": data["end_time"].strftime("%H:%M"),
            })

    return render(request, "booking/resources.html", {
        "form": form, "rooms": rooms, "equipment": equipment,
        "prefill": prefill, "found": len(rooms) + len(equipment),
    })


@login_required
def schedule_view(request, kind, pk):
    # календарь расписания на неделю
    resource = get_object_or_404(Room if kind == "room" else Equipment, pk=pk)

    day = timezone.localdate()
    if request.GET.get("date"):
        try:
            day = date.fromisoformat(request.GET["date"])
        except ValueError:
            messages.error(request, "Некорректная дата. Показана текущая неделя.")
    week_start = day - timedelta(days=day.weekday())

    days = week_schedule(resource, week_start)
    can_see_names = request.user.is_superuser
    for entry in days:
        for booking in entry["bookings"]:
            booking.mine = booking.responsible_id == request.user.pk
            booking.label = (
                booking.responsible.get_username() if can_see_names or booking.mine else "Занято"
            )

    return render(request, "booking/schedule.html", {
        "kind": kind, "resource": resource, "days": days,
        "week_start": week_start, "week_end": week_start + timedelta(days=6),
        "prev_week": week_start - timedelta(days=7),
        "next_week": week_start + timedelta(days=7),
        "today": timezone.localdate(),
    })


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
        initial = {key: request.GET[key] for key in ("date", "start_time", "end_time") if key in request.GET}
        if request.GET.get("room", "").isdigit():
            initial["resource"] = f"room:{request.GET['room']}"
        elif request.GET.get("equipment", "").isdigit():
            initial["resource"] = f"equipment:{request.GET['equipment']}"
        form = BookingForm(initial=initial, user=request.user)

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


# стата брони для админов

@login_required
def stats_view(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    if request.GET:
        form = StatsPeriodForm(request.GET)
    else:
        date_from, date_to = StatsPeriodForm.default_period()
        form = StatsPeriodForm({"date_from": date_from.isoformat(), "date_to": date_to.isoformat()})

    stats = None
    if form.is_valid():
        stats = booking_stats(form.cleaned_data["date_from"], form.cleaned_data["date_to"])
    return render(request, "booking/stats.html", {"form": form, "stats": stats})
