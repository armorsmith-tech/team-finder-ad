import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Project, Skill, User


class Command(BaseCommand):
    help = "Create three synthetic local accounts and a project for each (never modifies existing accounts)."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Optional password; otherwise generate one and display locally")

    @transaction.atomic
    def handle(self, *args, **options):
        accounts = [("anna", "Анна", "Тестовая", "Карта добрых дел", "Python"),
                    ("ivan", "Иван", "Учебный", "Планировщик команды", "Django"),
                    ("elena", "Елена", "Демонстрационная", "Обмен книгами", "JavaScript")]
        emails = [f"{slug}@teamfinder.example" for slug, *_ in accounts]
        existing = User.objects.filter(email__in=emails).count()
        if existing == len(accounts):
            self.stdout.write("Демонстрационные аккаунты уже существуют. Пароли и данные не изменены.")
            return
        if existing:
            raise CommandError("Часть демонстрационных адресов занята; данные не изменены.")
        password = options["password"] or secrets.token_urlsafe(18)
        users = []
        for slug, name, surname, title, skill_name in accounts:
            user = User.objects.create_user(f"{slug}@teamfinder.example", password, name=name, surname=surname,
                                            about="Вымышленный профиль для локальной проверки учебного проекта.")
            user.skills.add(Skill.objects.get_or_create(name=skill_name)[0])
            Project.objects.create(owner=user, name=title, description="Учебный pet-проект. Ищем команду для создания прототипа.")
            users.append(user)
        users[0].favorites.add(users[1].owned_projects.get())
        users[0].participating_projects.add(users[2].owned_projects.get())
        users[1].favorites.add(users[0].owned_projects.get())
        users[2].participating_projects.add(users[0].owned_projects.get())
        self.stdout.write(self.style.SUCCESS("Созданы 3 синтетических пользователя и 3 проекта."))
        self.stdout.write("Почта: " + ", ".join(emails))
        self.stdout.write("Локальный пароль: " + password)
