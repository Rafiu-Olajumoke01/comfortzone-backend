from django.urls import path

from .views import (
    AdminApplicationDetailView,
    AdminApplicationListView,
    AdminTeamDetailView,
    AdminTeamView,
    ApplicationCreateView,
    BarberDetailView,
    BarberListView,
    MyBarberProfileView,
)

urlpatterns = [
    path("", BarberListView.as_view(), name="barber-list"),
    path("me/", MyBarberProfileView.as_view(), name="barber-me"),
    path("<int:pk>/", BarberDetailView.as_view(), name="barber-detail"),
    path("admin/team/", AdminTeamView.as_view(), name="barber-admin-team"),
    path("admin/team/<int:pk>/", AdminTeamDetailView.as_view(), name="barber-admin-team-detail"),
    path("applications/", ApplicationCreateView.as_view(), name="barber-application-create"),
    path("admin/applications/", AdminApplicationListView.as_view(), name="barber-application-list"),
    path("admin/applications/<int:pk>/", AdminApplicationDetailView.as_view(), name="barber-application-detail"),
]