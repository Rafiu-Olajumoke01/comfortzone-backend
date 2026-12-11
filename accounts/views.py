from math import asin, cos, radians, sin, sqrt

from django.utils import timezone
from rest_framework.views import APIView
import uuid
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from rest_framework import serializers

from .models import Attendance, ShopLocation
from .serializers import ChangePasswordSerializer, RegisterSerializer, UserSerializer

User = get_user_model()


def distance_in_meters(lat1, lon1, lat2, lon2):
    r = 6371000
    p1, p2 = radians(lat1), radians(lat2)
    dp, dl = p2 - p1, radians(lon2 - lon1)
    a = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return int(2 * r * asin(sqrt(a)))


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def worked_seconds(rows):
    """Total time worked, counting overlapping sign-ins only once."""
    now = timezone.now()
    spans = sorted((r.signed_in_at, r.signed_out_at or now) for r in rows)
    total = 0
    start = end = None
    for s, e in spans:
        if end is None or s > end:
            if end is not None:
                total += (end - start).total_seconds()
            start, end = s, e
        else:
            end = max(end, e)
    if end is not None:
        total += (end - start).total_seconds()
    return total


def check_location(request, action="sign in", enforce=True):
    """Returns (lat, lng, distance). When the shop requires it, the barber must be at the shop."""
    lat = to_float(request.data.get("latitude"))
    lng = to_float(request.data.get("longitude"))
    shop = ShopLocation.objects.first()
    distance = None

    if shop and lat is not None and lng is not None:
        distance = distance_in_meters(float(shop.latitude), float(shop.longitude), lat, lng)

    if enforce and shop and shop.enforce:
        if distance is None:
            raise serializers.ValidationError({"detail": f"Allow location access to {action}."})
        if distance > shop.radius_meters:
            raise serializers.ValidationError({"detail": f"You must be at the shop to {action}."})

    return lat, lng, distance


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Lets users log in with their email, and returns their profile with the tokens."""

    def validate(self, attrs):
        email = (attrs.get("username") or "").strip()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            attrs["username"] = user.get_username()
        data = super().validate(attrs)

        if self.user.role == User.Role.BARBER:
            request = self.context["request"]
            lat, lng, distance = check_location(request, "sign in")

            already_in = Attendance.objects.filter(
                barber=self.user,
                signed_out_at__isnull=True,
                signed_in_at__date=timezone.localdate(),
            ).exists()
            if not already_in:
                Attendance.objects.create(
                    barber=self.user,
                    latitude=lat,
                    longitude=lng,
                    distance_meters=distance,
                )

        data["user"] = UserSerializer(self.user).data
        return data


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class LoginView(TokenObtainPairView):
    serializer_class = EmailTokenObtainPairSerializer
    permission_classes = [permissions.AllowAny]


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class TodayAttendanceView(APIView):
    def get(self, request):
        rows = Attendance.objects.filter(
            barber=request.user,
            signed_in_at__date=timezone.localdate(),
        ).order_by("signed_in_at")
        first = rows.first()
        last = rows.last()
        open_row = rows.filter(signed_out_at__isnull=True).last()
        worked = worked_seconds(rows)
        return Response(
            {
                "signed_in_at": first.signed_in_at if first else None,
                "signed_out_at": last.signed_out_at if last else None,
                "clocked_in": bool(open_row),
                "worked_minutes": int(worked // 60),
            }
        )


class ClockInView(APIView):
    def post(self, request):
        if request.user.role != User.Role.BARBER:
            return Response({"detail": "Only barbers can clock in."}, status=403)

        lat, lng, distance = check_location(request, "clock in")
        row = Attendance.objects.filter(
            barber=request.user,
            signed_out_at__isnull=True,
            signed_in_at__date=timezone.localdate(),
        ).first()
        if not row:
            row = Attendance.objects.create(
                barber=request.user,
                latitude=lat,
                longitude=lng,
                distance_meters=distance,
            )
        return Response({"signed_in_at": row.signed_in_at, "clocked_in": True})


class ClockOutView(APIView):
    def post(self, request):
        if request.user.role != User.Role.BARBER:
            return Response({"detail": "Only barbers can clock out."}, status=403)

        open_rows = Attendance.objects.filter(
            barber=request.user,
            signed_out_at__isnull=True,
            signed_in_at__date=timezone.localdate(),
        )
        if not open_rows.exists():
            return Response({"detail": "You are not clocked in."}, status=400)

        lat, lng, distance = check_location(request, "clock out", enforce=False)
        out_time = timezone.now()
        for row in open_rows:
            row.signed_out_at = out_time
            row.out_latitude = lat
            row.out_longitude = lng
            row.out_distance_meters = distance
            row.save()
        return Response({"signed_out_at": out_time, "clocked_in": False})


class ChangePasswordView(generics.GenericAPIView):
    serializer_class = ChangePasswordSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save()
        return Response({"detail": "Password changed."})

class GuestThrottle(AnonRateThrottle):
    rate = "60/hour"


class GuestView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [GuestThrottle]

    def post(self, request):
        name = (request.data.get("name") or "").strip()
        phone = (request.data.get("phone") or "").strip()
        email = (request.data.get("email") or "").strip().lower()

        if len(name) < 2 or len(phone) < 7 or "@" not in email:
            return Response(
                {"detail": "Please enter your name, phone number and email."},
                status=400,
            )

        first, _, last = name.partition(" ")
        user = User.objects.filter(email__iexact=email).first()

        if user:
            if user.role != User.Role.CUSTOMER or user.has_usable_password():
                return Response(
                    {"detail": "This email already has an account. Please log in."},
                    status=409,
                )
            user.first_name = first
            user.last_name = last.strip()
            user.phone = phone
            user.save()
        else:
            user = User.objects.create_user(
                username=f"guest_{uuid.uuid4().hex[:12]}",
                email=email,
                first_name=first,
                last_name=last.strip(),
                phone=phone,
            )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
            }
        )