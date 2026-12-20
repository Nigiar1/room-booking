from datetime import datetime, timedelta

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Equipment, Room

User = get_user_model()


class RegisterForm(UserCreationForm):
    email = forms.EmailField(
        required=False,
        label="Электронная почта"
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")
        labels = {
            "username": "Логин",
        }


def _combine(day, moment):
    return timezone.make_aware(datetime.combine(day, moment), timezone.get_current_timezone())


def _date_widget():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def _time_widget():
    return forms.TimeInput(attrs={"type": "time"}, format="%H:%M")


class BootstrapForm(forms.Form):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()

    def add_error(self, field, error):
        super().add_error(field, error)
        if field in self.fields:
            widget = self.fields[field].widget
            if "is-invalid" not in widget.attrs.get("class", ""):
                widget.attrs["class"] += " is-invalid"


class IntervalForm(BootstrapForm):
    # время дата начала конца брони

    date = forms.DateField(label="Дата", widget=_date_widget())
    start_time = forms.TimeField(label="Время начала", widget=_time_widget())
    end_time = forms.TimeField(label="Время окончания", widget=_time_widget())

    def clean(self):
        cleaned = super().clean()
        day, start, end = (cleaned.get(key) for key in ("date", "start_time", "end_time"))
        if day and start and end:
            starts_at, ends_at = _combine(day, start), _combine(day, end)
            if ends_at <= starts_at:
                self.add_error("end_time", "Время окончания должно быть позже времени начала.")
            elif starts_at < timezone.now():
                self.add_error("date", "Нельзя бронировать на уже прошедшее время.")
            else:
                cleaned["starts_at"], cleaned["ends_at"] = starts_at, ends_at
        return cleaned


class BookingForm(IntervalForm):
    field_order = ["resource", "date", "start_time", "end_time", "responsible"]

    resource = forms.ChoiceField(label="Ресурс")
    responsible = forms.ModelChoiceField(
        label="Ответственный", queryset=User.objects.none(), empty_label=None
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        rooms = [
            (f"room:{room.pk}", f"{room.name} — {room.location}, {room.capacity} мест")
            for room in Room.objects.filter(is_active=True)
        ]
        equipment = [
            (f"equipment:{item.pk}", f"{item.name} ({item.inventory_number})")
            for item in Equipment.objects.filter(condition=Equipment.Condition.AVAILABLE)
        ]
        self.fields["resource"].choices = [
            ("", "— выберите ресурс —"), ("Аудитории", rooms), ("Оборудование", equipment),
        ]
        if user.is_superuser:
            self.fields["responsible"].queryset = User.objects.filter(is_active=True).order_by(
                "username"
            )
            self.fields["responsible"].initial = user.pk
        else:
            del self.fields["responsible"]

    def clean_resource(self):
        kind, _, pk = self.cleaned_data["resource"].partition(":")
        model = Room if kind == "room" else Equipment
        try:
            return model.objects.get(pk=pk)
        except (model.DoesNotExist, ValueError):
            raise ValidationError("Выбранный ресурс не найден.")


class RescheduleForm(IntervalForm):
    """изменение даты брони"""


class ResourceFilterForm(BootstrapForm):
    KIND_CHOICES = [("", "Любой"), ("room", "Аудитории"), ("equipment", "Оборудование")]

    kind = forms.ChoiceField(label="Тип ресурса", choices=KIND_CHOICES, required=False)
    q = forms.CharField(label="Поиск по названию", required=False, max_length=100)
    min_capacity = forms.IntegerField(label="Вместимость от", min_value=1, required=False)
    category = forms.ChoiceField(label="Оборудование (категория)", required=False)
    date = forms.DateField(label="Дата", required=False, widget=_date_widget())
    start_time = forms.TimeField(label="Свободно с", required=False, widget=_time_widget())
    end_time = forms.TimeField(label="Свободно до", required=False, widget=_time_widget())
    only_available = forms.BooleanField(label="Только доступные для брони", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        categories = Equipment.objects.order_by("category").values_list(
            "category", flat=True
        ).distinct()
        self.fields["category"].choices = [("", "Любое")] + [(c, c) for c in categories]

    def clean(self):
        cleaned = super().clean()
        day, start, end = (cleaned.get(key) for key in ("date", "start_time", "end_time"))
        given = [value for value in (day, start, end) if value]
        if given and len(given) < 3:
            if not self.errors:
                raise ValidationError(
                    "Чтобы проверить свободное время, укажите дату, начало и окончание."
                )
        elif given:
            starts_at, ends_at = _combine(day, start), _combine(day, end)
            if ends_at <= starts_at:
                self.add_error("end_time", "Время окончания должно быть позже времени начала.")
            else:
                cleaned["starts_at"], cleaned["ends_at"] = starts_at, ends_at
        return cleaned


class StatsPeriodForm(BootstrapForm):
    date_from = forms.DateField(label="С даты", widget=_date_widget())
    date_to = forms.DateField(label="По дату (включительно)", widget=_date_widget())

    def clean(self):
        cleaned = super().clean()
        date_from, date_to = cleaned.get("date_from"), cleaned.get("date_to")
        if date_from and date_to and date_to < date_from:
            self.add_error("date_to", "Конец периода не может быть раньше начала.")
        return cleaned

    @staticmethod
    def default_period():
        today = timezone.localdate()
        return today - timedelta(days=30), today
