import uuid
from pathlib import Path

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse


def avatar_path(instance, filename):
    return f"avatars/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Superuser must have staff and superuser permissions")
        return self.create_user(email, password, **extra_fields)


class Skill(models.Model):
    name = models.CharField("Навык", max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="skill_name_ci_unique")]

    def __str__(self):
        return self.name


class User(AbstractUser):
    username = None
    first_name = None
    last_name = None
    email = models.EmailField("Электронная почта", unique=True)
    name = models.CharField("Имя", max_length=150)
    surname = models.CharField("Фамилия", max_length=150)
    about = models.TextField("О себе", blank=True, max_length=3000)
    avatar = models.ImageField("Аватар", upload_to=avatar_path, blank=True,
                               validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
    phone = models.CharField("Телефон", max_length=40, blank=True)
    github_url = models.URLField("GitHub", blank=True)
    skills = models.ManyToManyField(Skill, blank=True, related_name="users")
    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "surname"]

    class Meta:
        ordering = ["-date_joined", "-pk"]
        constraints = [models.UniqueConstraint(Lower("email"), name="user_email_ci_unique")]

    def get_full_name(self):
        return f"{self.name} {self.surname}".strip()

    def save(self, *args, **kwargs):
        self.email = self.email.lower()
        return super().save(*args, **kwargs)

    def get_short_name(self):
        return self.name

    def get_absolute_url(self):
        return reverse("users:detail", args=[self.pk])

    def __str__(self):
        return self.email


class Project(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Открыт"
        CLOSED = "closed", "Закрыт"

    name = models.CharField("Название проекта", max_length=200)
    description = models.TextField("Описание проекта", blank=True, max_length=10000)
    github_url = models.URLField("Репозиторий GitHub", blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="owned_projects")
    status = models.CharField("Статус", max_length=6, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField("Дата публикации", auto_now_add=True)
    participants = models.ManyToManyField(User, related_name="participating_projects", blank=True)
    favorited_by = models.ManyToManyField(User, related_name="favorites", blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.CheckConstraint(condition=models.Q(status__in=["open", "closed"]), name="valid_project_status")]

    def get_absolute_url(self):
        return reverse("projects:detail", args=[self.pk])

    def __str__(self):
        return self.name
