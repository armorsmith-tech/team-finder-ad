from django import forms
from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Project, Skill, User


class EmailFormMixin:
    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        existing = User.objects.filter(email__iexact=email)
        if getattr(self, "instance", None) and self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise ValidationError("Пользователь с такой почтой уже зарегистрирован.")
        return email


class RegistrationForm(EmailFormMixin, forms.ModelForm):
    password = forms.CharField(label="Пароль", strip=False, widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["name", "surname", "email", "password"]

    def _post_clean(self):
        super()._post_clean()
        if "password" in self.cleaned_data:
            try:
                password_validation.validate_password(self.cleaned_data["password"], self.instance)
            except ValidationError as error:
                self.add_error("password", error)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(label="Электронная почта")
    password = forms.CharField(label="Пароль", strip=False, widget=forms.PasswordInput)

    def __init__(self, request, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        if data.get("email") and data.get("password"):
            self.user = authenticate(self.request, email=data["email"].lower(), password=data["password"])
            if self.user is None:
                raise ValidationError("Неверная почта или пароль.")
        return data


class ProfileForm(EmailFormMixin, forms.ModelForm):
    skill_names = forms.CharField(label="Навыки (через запятую)", required=False, max_length=2500,
                                 widget=forms.TextInput(attrs={"list": "skill-options"}))

    class Meta:
        model = User
        fields = ["name", "surname", "email", "avatar", "about", "phone", "github_url"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["skill_names"].initial = ", ".join(self.instance.skills.values_list("name", flat=True))

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and hasattr(avatar, "content_type"):
            if avatar.size > 5 * 1024 * 1024:
                raise ValidationError("Аватар должен быть не больше 5 МБ.")
            if avatar.image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError("Допустимы только JPEG, PNG и WebP.")
        return avatar

    def clean_skill_names(self):
        names = list(dict.fromkeys(name.strip() for name in self.cleaned_data["skill_names"].split(",") if name.strip()))
        if len(names) > 25 or any(len(name) > 100 for name in names):
            raise ValidationError("До 25 навыков, каждый не длиннее 100 символов.")
        return names

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            skills = [Skill.objects.get_or_create(name__iexact=name, defaults={"name": name})[0]
                      for name in self.cleaned_data["skill_names"]]
            user.skills.set(skills)
        return user


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["name", "description", "github_url", "status"]
