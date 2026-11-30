# TeamFinder — итоговый проект, вариант 1

Рабочий Django backend для официальных `templates_var1` и `static`: регистрация,
вход по почте, личные профили и аватары, контакты, навыки, проекты, участие,
завершение, личное избранное и четыре фильтра пользователей. Главная показывает
открытые проекты; завершённые доступны по постоянной ссылке и в профиле автора.
Списки проектов, пользователей и избранного разбиты по 12 записей, новые первыми.
Изменять профиль может его владелец; проекты — автор или администратор с правами.
Для администратора доступна штатная `/admin/`: создание, блокировка, удаление
аккаунтов, смена чужих паролей, редактирование и удаление любых проектов.

Вариант 1 выбран, поскольку вариант преподавателя не был указан. Навыки профиля
входят в общую функциональность; фильтры по навыкам вариантов 2/3 не включены.
Оформление стартового набора сохранено. Зависимости закреплены в UTF-8
`requirements.txt`; исходные диапазоны — в `requirements.in`. Нужны Python 3.10+
и PostgreSQL; локальная проверка выполнена на Python 3.14 и PostgreSQL 18.

## Запуск с существующей PostgreSQL

```bash
uv venv .venv
uv pip install -r requirements.txt
cp .env_example .env
```

В `.env` задайте собственный `DJANGO_SECRET_KEY` (сгенерировать:
`.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))'`),
параметры отдельной PostgreSQL-базы и `DJANGO_DEBUG=True` для локального запуска.
Не публикуйте `.env`, uploads или демонстрационные пароли.

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver 127.0.0.1:8012
```

`seed_demo` создаёт трёх вымышленных пользователей `anna@teamfinder.example`,
`ivan@teamfinder.example`, `elena@teamfinder.example` и по проекту от каждого,
навыки, избранное и участие для демонстрации фильтров. Общий случайный пароль
печатается только при первом запуске. Повторный запуск не сбрасывает пароли и
не меняет данные. Флаг `--password` позволяет указать свой учебный пароль.
Письма и внешние сообщения приложение не отправляет.

## Изолированная локальная PostgreSQL без Docker

На этой машине подготовлен отдельный кластер `.local-postgres/`, приватный Unix
socket и порт 55439, без TCP и системных служб. Файлы данных и socket доступны
только владельцу, локальная аутентификация — PostgreSQL peer.

```bash
bash scripts/local_postgres.sh start
# При другом расположении бинарников: PG_BIN=/path/to/postgres/bin bash scripts/local_postgres.sh start
```

Для нового checkout укажите в `.env`:

```dotenv
POSTGRES_DB=team_finder
POSTGRES_USER=<ваш Unix-пользователь>
POSTGRES_PASSWORD=
POSTGRES_HOST=<абсолютный путь checkout>/.local-postgres/socket
POSTGRES_PORT=55439
```

Затем выполните миграции и запуск выше. Остановка:
`bash scripts/local_postgres.sh stop`. На уже подготовленной машине `.env`
создан с отдельным случайным ключом; первые demo credentials находятся в
`.local-postgres/demo-accounts.txt` и не входят в исходники/архив.

Docker — альтернативный путь: настройте TCP-параметры из `.env_example`, затем
`docker compose up -d db`. Этот путь не запускался; проверен приватный кластер.

## Проверки

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test core --noinput
uvx ruff check core team_finder manage.py
```

Тестовая PostgreSQL-роль должна иметь `CREATEDB` для временной тестовой базы.
Тесты проверяют регистрацию, нормализацию и уникальность почты, пароли и сессии,
блокировку, ownership, приватность избранного, CSRF, завершение, участие,
направления всех четырёх фильтров, пагинацию, навыки, экранирование и аватары.
Реальные пользователи, production, внешние аккаунты и платные API не нужны.
Это локальная учебная конфигурация; production-развёртывание не выполнено.
