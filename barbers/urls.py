from django.urls import path

from .views import (
    AdminApplicationDetailView,
    AdminApplicationListView,
    AdminJobApplicationDetailView,
    AdminJobApplicationListView,
    AdminTeamDetailView,
    AdminTeamView,
    ApplicationCreateView,
    BarberDetailView,
    BarberListView,
    JobApplicationCreateView,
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
    path("jobs/", JobApplicationCreateView.as_view(), name="job-application-create"),
    path("admin/jobs/", AdminJobApplicationListView.as_view(), name="job-application-list"),
    path("admin/jobs/<int:pk>/", AdminJobApplicationDetailView.as_view(), name="job-application-detail"),
]