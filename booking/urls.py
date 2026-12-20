from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("rooms/", views.rooms_view, name="rooms"),
    path("equipment/", views.equipment_view, name="equipment"),
    path("resources/", views.resources_view, name="resources"),
    path("schedule/room/<int:pk>/", views.schedule_view, {"kind": "room"}, name="room_schedule"),
    path(
        "schedule/equipment/<int:pk>/", views.schedule_view, {"kind": "equipment"},
        name="equipment_schedule",
    ),
    path("bookings/", views.my_bookings_view, name="my_bookings"),
    path("bookings/new/", views.booking_create_view, name="booking_create"),
    path("bookings/<int:pk>/edit/", views.booking_edit_view, name="booking_edit"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel_view, name="booking_cancel"),
    path("stats/", views.stats_view, name="stats"),
]
