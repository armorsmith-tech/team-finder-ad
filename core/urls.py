from django.urls import re_path

from . import views

user_patterns = [
    re_path(r"^register/?$", views.register, name="register"),
    re_path(r"^login/?$", views.sign_in, name="login"),
    re_path(r"^logout/?$", views.sign_out, name="logout"),
    re_path(r"^change-password/?$", views.change_password, name="change_password"),
    re_path(r"^edit-profile/?$", views.edit_profile, name="edit_profile"),
    re_path(r"^list/?$", views.users, name="list"),
    re_path(r"^skills/?$", views.skill_search, name="skills"),
    re_path(r"^(?P<pk>\d+)/skills/add/?$", views.skill_add, name="skill_add"),
    re_path(r"^(?P<pk>\d+)/skills/(?P<skill_pk>\d+)/remove/?$", views.skill_remove, name="skill_remove"),
    re_path(r"^(?P<pk>\d+)/?$", views.profile, name="detail"),
]

project_patterns = [
    re_path(r"^list/?$", views.projects, name="list"),
    re_path(r"^create-project/?$", views.project_edit, name="create"),
    re_path(r"^favorites/?$", views.favorites, name="favorites"),
    re_path(r"^(?P<pk>\d+)/edit/?$", views.project_edit, name="edit"),
    re_path(r"^(?P<pk>\d+)/complete/?$", views.project_complete, name="complete"),
    re_path(r"^(?P<pk>\d+)/toggle-participate/?$", views.toggle_participate, name="participate"),
    re_path(r"^(?P<pk>\d+)/toggle-favorite/?$", views.toggle_favorite, name="favorite"),
    re_path(r"^(?P<pk>\d+)/?$", views.project_detail, name="detail"),
]
