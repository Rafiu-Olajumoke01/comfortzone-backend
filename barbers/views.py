from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.permissions import AllowAny, BasePermission
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Attendance
from accounts.views import worked_seconds
from services.views import IsAdmin

from .models import Barber, BarberApplication, JobApplication
from .serializers import (
    BarberApplicationAdminSerializer,
    BarberApplicationCreateSerializer,
    BarberCreateSerializer,
    BarberProfileSerializer,
    BarberSerializer,
    JobApplicationAdminSerializer,
    JobApplicationCreateSerializer,
)

User = get_user_model()


class IsBarber(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "barber")


class BarberListView(generics.ListAPIView):
    queryset = Barber.objects.filter(is_active=True).select_related("user")
    serializer_class = BarberSerializer
    permission_classes = [AllowAny]


class BarberDetailView(generics.RetrieveAPIView):
    queryset = Barber.objects.filter(is_active=True).select_related("user")
    serializer_class = BarberSerializer
    permission_classes = [AllowAny]


class MyBarberProfileView(generics.RetrieveUpdateAPIView):
    """A barber reads and edits their own profile (bio and photo)."""

    serializer_class = BarberProfileSerializer
    permission_classes = [IsBarber]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        # Barbers made before profiles existed get one on first visit instead of a 404.
        barber, _ = Barber.objects.get_or_create(user=self.request.user)
        return barber


def _hhmm(moment):
    return timezone.localtime(moment).strftime("%H:%M") if moment else None


def _team_row(user, today_rows=None):
    """today_rows: this barber's Attendance rows for today, oldest first."""
    rows = today_rows or []
    first = rows[0] if rows else None
    last = rows[-1] if rows else None
    open_row = next((r for r in reversed(rows) if r.signed_out_at is None), None)
    worked = worked_seconds(rows)

    return {
        "id": user.id,
        "name": user.get_full_name() or user.username,
        "email": user.email,
        # Kept as before: signed in at any time today, and the first sign-in time.
        "clocked_in": first is not None,
        "since": _hhmm(first.signed_in_at) if first else None,
        # New: whether he is at work right now, when he last left, and total time worked today.
        "on_shift": open_row is not None,
        "signed_out_at": _hhmm(last.signed_out_at) if last and last.signed_out_at else None,
        "worked_minutes": int(worked // 60),
    }


class AdminTeamView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        today = timezone.localdate()
        barbers = User.objects.filter(role=User.Role.BARBER, is_active=True).order_by("first_name", "last_name")

        # One query for everyone's attendance today, not one per barber.
        rows_by_barber = {}
        for att in Attendance.objects.filter(
            barber__in=barbers, signed_in_at__date=today
        ).order_by("signed_in_at"):
            rows_by_barber.setdefault(att.barber_id, []).append(att)

        return Response([_team_row(b, rows_by_barber.get(b.id)) for b in barbers])

    def post(self, request):
        serializer = BarberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(_team_row(user), status=201)


class AdminTeamDetailView(APIView):
    """DELETE removes a barber from the team.

    It deactivates instead of deleting, so their past bookings and attendance
    stay in your records. They disappear from the team list, the public booking
    page, and can no longer log in.
    """

    permission_classes = [IsAdmin]

    def get(self, request, pk):
        user = get_object_or_404(User, pk=pk, role=User.Role.BARBER, is_active=True)
        barber, _ = Barber.objects.get_or_create(user=user)

        recent = list(Attendance.objects.filter(barber=user).order_by("-signed_in_at")[:14])
        today = timezone.localdate()
        today_rows = list(
            Attendance.objects.filter(barber=user, signed_in_at__date=today).order_by("signed_in_at")
        )

        profile = BarberProfileSerializer(barber, context={"request": request}).data
        return Response(
            {
                **profile,
                **_team_row(user, today_rows),  # the team uses the user id, not the profile id
                "member_since": user.date_joined.date().isoformat(),
                "recent_sign_ins": [timezone.localtime(a.signed_in_at).isoformat() for a in recent],
                "recent_attendance": [
                    {
                        "in": timezone.localtime(a.signed_in_at).isoformat(),
                        "out": timezone.localtime(a.signed_out_at).isoformat() if a.signed_out_at else None,
                    }
                    for a in recent
                ],
            }
        )

    def delete(self, request, pk):
        user = get_object_or_404(User, pk=pk, role=User.Role.BARBER)
        with transaction.atomic():
            user.is_active = False
            user.save(update_fields=["is_active"])
            Barber.objects.filter(user=user).update(is_active=False)
        return Response(status=204)


class ApplicationCreateView(generics.CreateAPIView):
    serializer_class = BarberApplicationCreateSerializer
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "application"


class AdminApplicationListView(generics.ListAPIView):
    queryset = BarberApplication.objects.prefetch_related("photos")
    serializer_class = BarberApplicationAdminSerializer
    permission_classes = [IsAdmin]


class AdminApplicationDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = BarberApplication.objects.prefetch_related("photos")
    serializer_class = BarberApplicationAdminSerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def perform_update(self, serializer):
        serializer.save(reviewed_at=timezone.now())

    def perform_destroy(self, instance):
        # Remove the uploaded files too, so they don't pile up on the server.
        for photo in instance.photos.all():
            photo.image.delete(save=False)
        if instance.video:
            instance.video.delete(save=False)
        instance.delete()


class JobApplicationCreateView(generics.CreateAPIView):
    """The public 'Explore opportunities' form. Needs a resume file."""

    serializer_class = JobApplicationCreateSerializer
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "application"


class AdminJobApplicationListView(generics.ListAPIView):
    queryset = JobApplication.objects.all()
    serializer_class = JobApplicationAdminSerializer
    permission_classes = [IsAdmin]


class AdminJobApplicationDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = JobApplication.objects.all()
    serializer_class = JobApplicationAdminSerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def perform_update(self, serializer):
        serializer.save(reviewed_at=timezone.now())

    def perform_destroy(self, instance):
        if instance.resume:
            instance.resume.delete(save=False)
        instance.delete()