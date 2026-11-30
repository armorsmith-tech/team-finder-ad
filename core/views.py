import json

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import (
    require_http_methods,
    require_POST,
    require_safe,
)

from .forms import LoginForm, ProfileForm, ProjectForm, RegistrationForm
from .models import Project, Skill, User


def listing(request, queryset, template, **context):
    query = request.GET.copy()
    query.pop("page", None)
    context.update(page_obj=Paginator(queryset, 12).get_page(request.GET.get("page")),
                   query_prefix=f"{query.urlencode()}&" if query else "")
    return render(request, template, context)


@require_http_methods(["GET", "POST"])
def register(request):
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error("email", "Пользователь с такой почтой уже зарегистрирован.")
        else:
            messages.success(request, "Аккаунт создан. Войдите в систему.")
            return redirect("users:login")
    return render(request, "users/register.html", {"form": form})


@require_http_methods(["GET", "POST"])
def sign_in(request):
    form = LoginForm(request, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        destination = request.GET.get("next", "")
        if url_has_allowed_host_and_scheme(destination, {request.get_host()}, require_https=request.is_secure()):
            return redirect(destination)
        return redirect("projects:list")
    return render(request, "users/login.html", {"form": form})


@login_required
@require_POST
def sign_out(request):
    logout(request)
    return redirect("projects:list")


@login_required
@require_http_methods(["GET", "POST"])
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Пароль изменён.")
        return redirect(user)
    return render(request, "users/change_password.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
def edit_profile(request):
    form = ProfileForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            form.add_error(None, "Данные изменились. Проверьте почту и повторите сохранение.")
        else:
            return redirect(user)
    return render(request, "users/edit_profile.html", {"form": form, "skills": Skill.objects.all()})


@require_safe
@ensure_csrf_cookie
def profile(request, pk):
    user = get_object_or_404(User.objects.prefetch_related("skills", "owned_projects__participants"), pk=pk, is_active=True)
    return render(request, "users/user-details.html", {"profile_user": user})


@require_safe
def users(request):
    queryset = User.objects.filter(is_active=True)
    active_filter = request.GET.get("filter", "")
    if active_filter:
        if not request.user.is_authenticated:
            return redirect(f"/users/login/?next={request.get_full_path()}")
        filters = {
            "owners-of-favorite-projects": {"owned_projects__favorited_by": request.user},
            "owners-of-participating-projects": {"owned_projects__participants": request.user},
            "interested-in-my-projects": {"favorites__owner": request.user},
            "participants-of-my-projects": {"participating_projects__owner": request.user},
        }
        if active_filter not in filters:
            return HttpResponseBadRequest("Неизвестный фильтр")
        queryset = queryset.filter(**filters[active_filter]).distinct()
    return listing(request, queryset, "users/participants.html", active_filter=active_filter)


@require_safe
@ensure_csrf_cookie
def projects(request):
    queryset = Project.objects.filter(status=Project.Status.OPEN).select_related("owner").prefetch_related("participants", "favorited_by")
    return listing(request, queryset, "projects/project_list.html", projects=queryset)


@require_safe
@ensure_csrf_cookie
def project_detail(request, pk):
    project = get_object_or_404(Project.objects.select_related("owner").prefetch_related("participants", "favorited_by"), pk=pk)
    return render(request, "projects/project-details.html", {"project": project})


@login_required
@require_http_methods(["GET", "POST"])
def project_edit(request, pk=None):
    project = get_object_or_404(Project, pk=pk) if pk else Project(owner=request.user)
    if pk and project.owner_id != request.user.pk and not request.user.has_perm("core.change_project"):
        raise PermissionDenied
    form = ProjectForm(request.POST if request.method == "POST" else None, instance=project)
    if request.method == "POST" and form.is_valid():
        return redirect(form.save())
    return render(request, "projects/create-project.html", {"form": form, "is_edit": bool(pk)})


@login_required
@require_POST
@transaction.atomic
def project_complete(request, pk):
    project = get_object_or_404(Project.objects.select_for_update(), pk=pk)
    if project.owner_id != request.user.pk and not request.user.has_perm("core.change_project"):
        raise PermissionDenied
    project.status = Project.Status.CLOSED
    project.save(update_fields=["status"])
    return JsonResponse({"status": "ok"})


@login_required
@require_POST
@transaction.atomic
def toggle_participate(request, pk):
    project = get_object_or_404(Project.objects.select_for_update(), pk=pk)
    if project.owner_id == request.user.pk:
        return JsonResponse({"status": "error", "error": "Автор уже руководит проектом."}, status=400)
    participating = project.participants.filter(pk=request.user.pk).exists()
    if participating:
        project.participants.remove(request.user)
    elif project.status == Project.Status.CLOSED:
        return JsonResponse({"status": "error", "error": "Проект завершён."}, status=400)
    else:
        project.participants.add(request.user)
    return JsonResponse({"status": "ok", "participant": not participating})


@login_required
@require_POST
@transaction.atomic
def toggle_favorite(request, pk):
    project = get_object_or_404(Project.objects.select_for_update(), pk=pk)
    favorite = project.favorited_by.filter(pk=request.user.pk).exists()
    if favorite:
        project.favorited_by.remove(request.user)
    else:
        project.favorited_by.add(request.user)
    return JsonResponse({"status": "ok", "favorite": not favorite})


@login_required
@require_safe
@ensure_csrf_cookie
def favorites(request):
    queryset = request.user.favorites.select_related("owner").prefetch_related("participants")
    return listing(request, queryset, "projects/favorite_projects.html")


@require_safe
def skill_search(request):
    return JsonResponse(list(Skill.objects.filter(name__icontains=request.GET.get("q", "")[:100]).values("id", "name")[:10]), safe=False)


@login_required
@require_POST
@transaction.atomic
def skill_add(request, pk):
    if int(pk) != request.user.pk:
        raise PermissionDenied
    user = User.objects.select_for_update().get(pk=pk)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError
        if "skill_id" in data:
            skill_id = data["skill_id"]
            if not isinstance(skill_id, (str, int)):
                raise ValueError
            skill = get_object_or_404(Skill, pk=int(skill_id))
        else:
            name = data.get("name")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
                raise ValueError
            skill, _ = Skill.objects.get_or_create(name__iexact=name.strip(), defaults={"name": name.strip()})
    except (ValueError, TypeError, UnicodeDecodeError):
        return JsonResponse({"error": "Некорректный навык"}, status=400)
    if user.skills.count() >= 25 and not user.skills.filter(pk=skill.pk).exists():
        return JsonResponse({"error": "Можно добавить до 25 навыков"}, status=400)
    user.skills.add(skill)
    return JsonResponse({"id": skill.pk, "name": skill.name})


@login_required
@require_POST
def skill_remove(request, pk, skill_pk):
    if int(pk) != request.user.pk:
        raise PermissionDenied
    request.user.skills.remove(get_object_or_404(Skill, pk=skill_pk))
    return JsonResponse({"status": "ok"})
