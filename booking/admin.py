from django.contrib import admin

from .models import Booking, BookingChange, Equipment, Room


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "capacity", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "location")


@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ("inventory_number", "name", "category", "condition", "room")
    list_filter = ("condition", "category")
    search_fields = ("inventory_number", "name")
    list_select_related = ("room",)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Booking)
class BookingAdmin(ReadOnlyAdmin):
    list_display = ("id", "resource", "responsible", "starts_at", "ends_at", "status")
    list_filter = ("status", "starts_at")
    search_fields = ("responsible__username", "room__name", "equipment__inventory_number")
    list_select_related = ("responsible", "room", "equipment")


@admin.register(BookingChange)
class BookingChangeAdmin(ReadOnlyAdmin):
    list_display = ("booking", "action", "actor", "status", "changed_at")
    list_filter = ("action", "status")
    list_select_related = ("booking__room", "booking__equipment", "actor")
