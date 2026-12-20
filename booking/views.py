
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST

from .forms import BookingForm, RegisterForm
from .models import Equipment, Room
from .services import create_booking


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
                # Конфликт по времени, недоступный ресурс и т. п. — сообщения из services.py.
                for message in error.messages:
                    form.add_error(None, message)
            else:
                messages.success(request, "Бронирование создано.")
                return redirect("booking_create")
    else:
        form = BookingForm(user=request.user)

    return render(request, "booking/booking_form.html", {
        "form": form, "title": "Новое бронирование", "submit_label": "Забронировать",
    })
