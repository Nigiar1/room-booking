# Бронирование учебных аудиторий и оборудования

Учебный проект на Django. В репозитории есть схема SQLite, миграции, каталог ресурсов в панели Django, операции с бронированиями и демонстрационные данные.

## Локальный запуск

Нужны Git и Python 3.11–3.14. Если репозиторий приватный, прими приглашение GitHub и используй учётную запись с доступом.

```bash
git clone https://github.com/Nigiar1/room-booking.git
cd room-booking
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

В Windows в PowerShell создай окружение командой `py -m venv .venv` и используй `.\.venv\Scripts\python.exe` вместо `python` во всех последующих командах. Для запуска сервера оставь терминал открытым.

Открой [панель администратора](http://127.0.0.1:8000/admin/). При первом запуске `seed_demo` выводит случайные пароли для `demo_admin` и `demo_user`. Первая учётная запись открывает админку. Вторая предназначена для пользовательских сценариев. Если пароль потерялся, его можно задать заново командой `python manage.py changepassword demo_admin` или `python manage.py changepassword demo_user`. Для самостоятельного создания администратора есть команда `python manage.py createsuperuser`.

Обычный запуск создаёт `db.sqlite3` в корне проекта. Набор демонстрационных данных локальный. Чтобы выбрать другой файл, задай переменную окружения `ROOM_BOOKING_DB`.

## База данных и проверки

- [Схема, миграции и подключение к серверным маршрутам](docs/database.md)
- [Протокол проверок](docs/checks.md)

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Чтобы дополнительно проверить одновременное бронирование на файловой SQLite, запусти тесты с отдельным временным файлом. На macOS и Linux:

```bash
test_dir=$(mktemp -d)
ROOM_BOOKING_TEST_DB="$test_dir/test.sqlite3" python manage.py test
rmdir "$test_dir"
```

В PowerShell задай `$env:ROOM_BOOKING_TEST_DB = Join-Path ([System.IO.Path]::GetTempPath()) ("room-booking-" + [guid]::NewGuid() + ".sqlite3")` перед командой `python manage.py test`, затем выполни `Remove-Item Env:ROOM_BOOKING_TEST_DB`.
