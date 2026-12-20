from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("rooms/", views.rooms_view, name="rooms"),
    path("equipment/", views.equipment_view, name="equipment"),
    path("bookings/new/", views.booking_create_view, name="booking_create"),
]
