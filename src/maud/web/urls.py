from django.contrib.auth.views import LogoutView
from django.urls import path

from maud.web.views import ShellLoginView, dashboard, dashboard_policies

urlpatterns = [
    path("", dashboard, name="dashboard"),
    path("painel/apolices/", dashboard_policies, name="dashboard_policies"),
    path("login/", ShellLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
