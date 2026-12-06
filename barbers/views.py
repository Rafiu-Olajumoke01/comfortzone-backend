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
from services.views import IsAdmin

from .models import Barber, BarberApplication
from .serializers import (
    BarberApplicationAdminSerializer,
    BarberApplicationCreateSerializer,
    BarberCreateSerializer,
    BarberProfileSerializer,
    BarberSerializer,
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


def _team_row(user, first_signin=None):
    return {
        "id": user.id,
        "name": user.get_full_name() or user.username,
        "email": user.email,
        "clocked_in": first_signin is not None,
        "since": timezone.localtime(first_signin.signed_in_at).strftime("%H:%M") if first_signin else None,
    }


class AdminTeamView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        today = timezone.localdate()
        barbers = User.objects.filter(role=User.Role.BARBER, is_active=True).order_by("first_name", "last_name")

        # One query for everyone's first sign-in today, not one per barber.
        first_by_barber = {}
        for att in Attendance.objects.filter(
            barber__in=barbers, signed_in_at__date=today
        ).order_by("signed_in_at"):
            first_by_barber.setdefault(att.barber_id, att)

        return Response([_team_row(b, first_by_barber.get(b.id)) for b in barbers])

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

        sign_ins = list(Attendance.objects.filter(barber=user).order_by("-signed_in_at")[:14])
        today = timezone.localdate()
        first_today = (
            Attendance.objects.filter(barber=user, signed_in_at__date=today).order_by("signed_in_at").first()
        )

        profile = BarberProfileSerializer(barber, context={"request": request}).data
        return Response(
            {
                **profile,
                "id": user.id,  # the team uses the user id, not the profile id
                "name": user.get_full_name() or user.username,
                "clocked_in": first_today is not None,
                "since": timezone.localtime(first_today.signed_in_at).strftime("%H:%M") if first_today else None,
                "member_since": user.date_joined.date().isoformat(),
                "recent_sign_ins": [timezone.localtime(a.signed_in_at).isoformat() for a in sign_ins],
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


class AdminApplicationDetailView(generics.RetrieveUpdateAPIView):
    queryset = BarberApplication.objects.prefetch_related("photos")
    serializer_class = BarberApplicationAdminSerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        serializer.save(reviewed_at=timezone.now())