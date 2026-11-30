import io
import json
import tempfile

from django.contrib.auth.models import Permission
from django.core import management
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Project, Skill, User

PASSWORD = "Learning-only-J7!a9c"


class TeamFinderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner@example.test", PASSWORD, name="Автор", surname="Первый")
        cls.member = User.objects.create_user("member@example.test", PASSWORD, name="Участник", surname="Второй")
        cls.other = User.objects.create_user("other@example.test", PASSWORD, name="Гость", surname="Третий")
        cls.project = Project.objects.create(owner=cls.owner, name="Учебный проект", description="Описание")

    def authenticate(self, user=None):
        self.client.force_login(user or self.owner)

    def endpoint(self, name, project=None):
        return reverse(f"projects:{name}", args=[(project or self.project).pk])

    def test_registration_hashes_password_and_redirects_to_login(self):
        response = self.client.post(reverse("users:register"), {
            "name": "Анна", "surname": "Тестовая", "email": "ANNA@EXAMPLE.TEST", "password": PASSWORD})
        self.assertRedirects(response, reverse("users:login"))
        user = User.objects.get(email="anna@example.test")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_registration_requires_fields_and_strong_password(self):
        response = self.client.post(reverse("users:register"), {"email": "invalid", "password": "123"})
        self.assertEqual(set(response.context["form"].errors), {"name", "surname", "email", "password"})
        self.assertEqual(User.objects.count(), 3)

    def test_duplicate_email_is_case_insensitive(self):
        response = self.client.post(reverse("users:register"), {
            "name": "X", "surname": "Y", "email": self.owner.email.upper(), "password": PASSWORD})
        self.assertIn("email", response.context["form"].errors)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create(email=self.owner.email.upper(), name="X", surname="Y")

    def test_email_login_and_safe_next(self):
        response = self.client.post(reverse("users:login") + "?next=https://evil.example/", {
            "email": self.owner.email.upper(), "password": PASSWORD})
        self.assertRedirects(response, reverse("projects:list"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.owner.pk)
        self.client.logout()
        response = self.client.post(reverse("users:login") + "?next=/users/list", {
            "email": self.owner.email, "password": PASSWORD})
        self.assertRedirects(response, "/users/list")

    def test_inactive_account_cannot_login(self):
        self.owner.is_active = False
        self.owner.save()
        response = self.client.post(reverse("users:login"), {"email": self.owner.email, "password": PASSWORD})
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_is_post_only(self):
        self.authenticate()
        self.assertEqual(self.client.get(reverse("users:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("users:logout")), reverse("projects:list"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_password_change_preserves_session_and_invalidates_old_password(self):
        self.authenticate()
        new = "Another-study-H8!pass"
        response = self.client.post(reverse("users:change_password"), {
            "old_password": PASSWORD, "new_password1": new, "new_password2": new})
        self.assertRedirects(response, self.owner.get_absolute_url())
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password(new))
        self.assertFalse(self.owner.check_password(PASSWORD))
        self.assertEqual(self.client.get(reverse("users:edit_profile")).status_code, 200)

    def test_guest_can_read_but_cannot_mutate(self):
        for url in ["/", reverse("users:list"), self.owner.get_absolute_url(), self.project.get_absolute_url()]:
            self.assertEqual(self.client.get(url).status_code, 200)
        for url in [reverse("projects:create"), reverse("projects:favorites"), reverse("users:edit_profile"),
                    reverse("users:change_password"), self.endpoint("edit")]:
            self.assertEqual(self.client.get(url).status_code, 302)
        for action in ["complete", "participate", "favorite"]:
            self.assertEqual(self.client.post(self.endpoint(action)).status_code, 302)
        self.assertFalse(self.project.favorited_by.exists())
        self.assertFalse(self.project.participants.exists())

    def test_profile_uses_target_data_and_current_user_header(self):
        self.authenticate(self.member)
        response = self.client.get(self.owner.get_absolute_url())
        self.assertEqual(response.context["profile_user"], self.owner)
        self.assertContains(response, f'data-user-id="{self.owner.pk}"')
        self.assertNotContains(response, 'id="add-skill-btn"')
        self.assertContains(response, self.member.get_full_name())

    def test_profile_edit_is_self_only_and_applies_on_save(self):
        self.authenticate(self.member)
        url = reverse("users:edit_profile")
        self.client.get(url)
        self.member.refresh_from_db()
        self.assertEqual(self.member.name, "Участник")
        response = self.client.post(url, {"name": "Новое", "surname": "Имя", "email": "NEW@example.test",
                                        "about": "Описание", "phone": "+70000000000", "github_url": "https://github.com/example",
                                        "skill_names": "Python, Django", "id": self.owner.pk, "is_superuser": "true"})
        self.assertRedirects(response, self.member.get_absolute_url())
        self.member.refresh_from_db()
        self.owner.refresh_from_db()
        self.assertEqual(self.member.email, "new@example.test")
        self.assertEqual(self.owner.name, "Автор")
        self.assertFalse(self.member.is_superuser)
        self.assertEqual(set(self.member.skills.values_list("name", flat=True)), {"Python", "Django"})

    def test_profile_rejects_duplicate_email_and_invalid_url(self):
        self.authenticate(self.member)
        response = self.client.post(reverse("users:edit_profile"), {
            "name": "X", "surname": "Y", "email": self.owner.email.upper(), "github_url": "javascript:alert(1)"})
        self.assertIn("email", response.context["form"].errors)
        self.assertIn("github_url", response.context["form"].errors)

    def test_avatar_validation_and_upload(self):
        self.authenticate()
        data = {"name": "Автор", "surname": "Первый", "email": self.owner.email}
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            bad = SimpleUploadedFile("avatar.png", b"not an image", content_type="image/png")
            response = self.client.post(reverse("users:edit_profile"), {**data, "avatar": bad})
            self.assertIn("avatar", response.context["form"].errors)
            image = io.BytesIO()
            Image.new("RGB", (8, 8)).save(image, "PNG")
            good = SimpleUploadedFile("avatar.png", image.getvalue(), content_type="image/png")
            self.assertEqual(self.client.post(reverse("users:edit_profile"), {**data, "avatar": good}).status_code, 302)
            self.owner.refresh_from_db()
            self.assertTrue(self.owner.avatar.name.startswith("avatars/"))
            self.assertNotEqual(self.owner.avatar.name, "avatars/avatar.png")

    def test_project_create_ignores_forged_owner(self):
        self.authenticate(self.member)
        response = self.client.post(reverse("projects:create"), {
            "name": "Новый", "description": "Текст", "status": "open", "owner": self.owner.pk})
        project = Project.objects.get(name="Новый")
        self.assertEqual(project.owner, self.member)
        self.assertRedirects(response, project.get_absolute_url())

    def test_project_validation_and_edit_prefill(self):
        self.authenticate()
        response = self.client.get(self.endpoint("edit"))
        self.assertEqual(response.context["form"].initial["name"], self.project.name)
        response = self.client.post(self.endpoint("edit"), {"name": "", "status": "unknown"})
        self.assertEqual(set(response.context["form"].errors), {"name", "status"})
        response = self.client.post(self.endpoint("edit"), {"name": "Обновлён", "status": "closed"})
        self.assertRedirects(response, self.project.get_absolute_url())
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "closed")

    def test_other_user_cannot_edit_or_complete_project(self):
        self.authenticate(self.member)
        for response in [self.client.get(self.endpoint("edit")),
                         self.client.post(self.endpoint("edit"), {"name": "Взлом", "status": "closed"}),
                         self.client.post(self.endpoint("complete"))]:
            self.assertEqual(response.status_code, 403)
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "open")

    def test_completion_removes_project_from_active_feed_but_keeps_detail(self):
        self.authenticate()
        self.assertEqual(self.client.get(self.endpoint("complete")).status_code, 405)
        self.assertEqual(self.client.post(self.endpoint("complete")).json(), {"status": "ok"})
        self.assertNotContains(self.client.get("/"), self.project.name)
        self.assertEqual(self.client.get(self.project.get_absolute_url()).status_code, 200)

    def test_participation_join_leave_closed_and_author(self):
        self.authenticate()
        self.assertEqual(self.client.post(self.endpoint("participate")).status_code, 400)
        self.authenticate(self.member)
        self.assertTrue(self.client.post(self.endpoint("participate")).json()["participant"])
        self.assertTrue(self.project.participants.filter(pk=self.member.pk).exists())
        self.project.status = "closed"
        self.project.save()
        self.assertFalse(self.client.post(self.endpoint("participate")).json()["participant"])
        self.assertEqual(self.client.post(self.endpoint("participate")).status_code, 400)

    def test_favorites_are_private_and_toggle_is_user_scoped(self):
        self.authenticate(self.member)
        self.assertTrue(self.client.post(self.endpoint("favorite")).json()["favorite"])
        self.assertContains(self.client.get(reverse("projects:favorites")), self.project.name)
        self.authenticate(self.other)
        self.assertNotContains(self.client.get(reverse("projects:favorites") + f"?user={self.member.pk}"), self.project.name)
        self.client.post(self.endpoint("favorite"))
        self.authenticate(self.member)
        self.assertFalse(self.client.post(self.endpoint("favorite")).json()["favorite"])
        self.assertTrue(self.other.favorites.filter(pk=self.project.pk).exists())

    def test_participant_filters_use_correct_direction(self):
        other_project = Project.objects.create(owner=self.member, name="Другой проект")
        self.owner.favorites.add(other_project)
        self.owner.participating_projects.add(other_project)
        self.other.favorites.add(self.project)
        self.project.participants.add(self.other)
        self.authenticate()
        expected = {"owners-of-favorite-projects": self.member, "owners-of-participating-projects": self.member,
                    "interested-in-my-projects": self.other, "participants-of-my-projects": self.other}
        for active_filter, user in expected.items():
            response = self.client.get(reverse("users:list"), {"filter": active_filter})
            self.assertEqual(list(response.context["page_obj"]), [user], active_filter)
        self.assertEqual(self.client.get(reverse("users:list"), {"filter": "invalid"}).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("users:list"), {"filter": "participants-of-my-projects"}).status_code, 302)

    def test_pagination_twelve_and_newest_first(self):
        Project.objects.bulk_create([Project(owner=self.owner, name=f"Проект {n}") for n in range(13)])
        response = self.client.get("/")
        self.assertEqual(len(response.context["page_obj"]), 12)
        self.assertEqual(response.context["page_obj"][0].name, "Проект 12")
        self.assertEqual(len(self.client.get("/", {"page": 2}).context["page_obj"]), 2)
        User.objects.bulk_create([User(email=f"user{n}@example.test", name="Тест", surname=str(n)) for n in range(12)])
        response = self.client.get(reverse("users:list"))
        self.assertEqual(len(response.context["page_obj"]), 12)
        self.assertEqual(response.context["page_obj"][0].surname, "11")
        self.assertEqual(len(self.client.get(reverse("users:list"), {"page": 2}).context["page_obj"]), 3)

    def test_skill_search_add_remove_and_cross_user_protection(self):
        Skill.objects.bulk_create([Skill(name=f"Python {n:02}") for n in range(15)])
        self.assertEqual(len(self.client.get(reverse("users:skills"), {"q": "Python"}).json()), 10)
        self.authenticate()
        add_url = reverse("users:skill_add", args=[self.owner.pk])
        response = self.client.post(add_url, json.dumps({"name": "Django"}), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        skill_id = response.json()["id"]
        self.assertEqual(self.client.post(add_url, json.dumps({"name": "django"}), content_type="application/json").json()["id"], skill_id)
        self.assertEqual(self.owner.skills.count(), 1)
        self.authenticate(self.member)
        self.assertEqual(self.client.post(add_url, "{}", content_type="application/json").status_code, 403)
        remove = reverse("users:skill_remove", args=[self.owner.pk, skill_id])
        self.assertEqual(self.client.post(remove).status_code, 403)
        self.authenticate()
        self.assertEqual(self.client.post(remove).status_code, 200)
        self.assertFalse(self.owner.skills.exists())
        for body in ["[]", "null", "{", '{"name":42}', '{"name":""}', '{"skill_id":[]}']:
            self.assertEqual(self.client.post(add_url, body, content_type="application/json").status_code, 400)

    def test_skills_are_escaped_in_profile(self):
        self.owner.skills.add(Skill.objects.create(name='<img src=x onerror="alert(1)">'))
        response = self.client.get(self.owner.get_absolute_url())
        self.assertContains(response, "&lt;img")
        self.assertNotContains(response, '<img src=x onerror="alert(1)">')

    def test_mutations_require_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        for url in [self.endpoint("complete"), self.endpoint("favorite"), self.endpoint("participate"),
                    reverse("users:logout"), reverse("users:skill_add", args=[self.owner.pk])]:
            self.assertEqual(client.post(url).status_code, 403)
        client.get(self.project.get_absolute_url())
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(self.endpoint("favorite"), HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_admin_can_manage_projects_users_and_passwords(self):
        admin = User.objects.create_superuser("admin@example.test", PASSWORD, name="Админ", surname="Тестовый")
        self.authenticate(admin)
        self.assertEqual(self.client.get(self.endpoint("edit")).status_code, 200)
        self.assertEqual(self.client.post(self.endpoint("complete")).status_code, 200)
        for url in ["/admin/core/user/", "/admin/core/user/add/", f"/admin/core/user/{self.member.pk}/password/",
                    f"/admin/core/project/{self.project.pk}/change/", f"/admin/core/project/{self.project.pk}/delete/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_staff_without_permission_cannot_edit_others_project(self):
        self.member.is_staff = True
        self.member.save()
        self.authenticate(self.member)
        self.assertEqual(self.client.get(self.endpoint("edit")).status_code, 403)
        self.member.user_permissions.add(Permission.objects.get(codename="change_project"))
        self.assertEqual(self.client.get(self.endpoint("edit")).status_code, 200)

    def test_synthetic_seed_is_repeatable_without_resetting_passwords(self):
        output = io.StringIO()
        management.call_command("seed_demo", password=PASSWORD, stdout=output)
        for user in User.objects.filter(email__endswith="@teamfinder.example"):
            self.assertEqual(user.owned_projects.count(), 1)
            self.assertTrue(user.check_password(PASSWORD))
        management.call_command("seed_demo", password="do-not-change", stdout=output)
        self.assertEqual(User.objects.filter(email__endswith="@teamfinder.example").count(), 3)
        self.assertTrue(User.objects.get(email="anna@teamfinder.example").check_password(PASSWORD))

    def test_admin_creates_blocks_changes_password_and_deletes(self):
        admin = User.objects.create_superuser("admin2@example.test", PASSWORD, name="Админ", surname="Тестовый")
        self.authenticate(admin)
        response = self.client.post("/admin/core/user/add/", {
            "email": "ADMIN-CREATED@example.test", "name": "Создан", "surname": "Админом",
            "password1": PASSWORD, "password2": PASSWORD, "usable_password": "true", "_save": "1"})
        self.assertEqual(response.status_code, 302)
        created = User.objects.get(email="admin-created@example.test")
        self.assertTrue(created.check_password(PASSWORD))
        response = self.client.post(f"/admin/core/user/{created.pk}/password/", {
            "password1": "Changed-local-J9!pwd", "password2": "Changed-local-J9!pwd", "usable_password": "true"})
        self.assertEqual(response.status_code, 302)
        created.refresh_from_db()
        self.assertTrue(created.check_password("Changed-local-J9!pwd"))
        response = self.client.post(f"/admin/core/user/{created.pk}/change/", {
            "email": created.email, "name": created.name, "surname": created.surname,
            "date_joined_0": created.date_joined.strftime("%Y-%m-%d"),
            "date_joined_1": created.date_joined.strftime("%H:%M:%S"), "_save": "1"})
        self.assertEqual(response.status_code, 302)
        created.refresh_from_db()
        self.assertFalse(created.is_active)
        self.assertEqual(self.client.post(f"/admin/core/project/{self.project.pk}/delete/", {"post": "yes"}).status_code, 302)
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
        self.assertEqual(self.client.post(f"/admin/core/user/{created.pk}/delete/", {"post": "yes"}).status_code, 302)
        self.assertFalse(User.objects.filter(pk=created.pk).exists())
