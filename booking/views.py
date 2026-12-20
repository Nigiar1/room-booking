
from .models import Room, Equipment

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST

from .forms import RegisterForm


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
