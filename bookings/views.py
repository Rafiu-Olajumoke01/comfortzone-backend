from datetime import date as date_type, datetime, time, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from services.models import Service

from .hours import opening_hours
from .models import Booking
from .serializers import BookingSerializer


def visible_bookings(user):
    queryset = Booking.objects.filter(is_deleted=False).select_related("service", "customer")
    if user.role in ("admin", "barber"):
        return queryset
    return queryset.filter(customer=user)

class CancelBookingView(APIView):
    def post(self, request, pk):
        booking = get_object_or_404(visible_bookings(request.user), pk=pk)
        if booking.status in (Booking.Status.COMPLETED, Booking.Status.CANCELLED):
            return Response({"detail": "This booking can no longer be cancelled."}, status=400)
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status"])
        return Response(BookingSerializer(booking).data)


class DeleteBookingView(APIView):
    def post(self, request, pk):
        if request.user.role != "admin":
            return Response({"detail": "Only the admin can delete a booking."}, status=403)
        booking = get_object_or_404(Booking.objects.filter(is_deleted=False), pk=pk)
        booking.is_deleted = True
        booking.deleted_at = timezone.now()
        booking.save(update_fields=["is_deleted", "deleted_at"])
        return Response({"id": booking.id})


class AvailabilityView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            service = Service.objects.get(pk=request.query_params["service"], is_active=True)
            day = date_type.fromisoformat(request.query_params["date"])
        except (KeyError, ValueError, Service.DoesNotExist):
            return Response({"detail": "Provide a valid service and date (YYYY-MM-DD)."}, status=400)

        opens, closes = opening_hours(day)
        open_at = datetime.combine(day, opens)
        close_at = datetime.combine(day, closes)
        step = timedelta(minutes=30)
        length = timedelta(minutes=service.duration_minutes)

        today = timezone.localdate()
        now_time = timezone.localtime().time()

        slots = []
        current = open_at
        while current + length <= close_at:
            if day != today or current.time() > now_time:
                slots.append(current.time().strftime("%H:%M"))
            current += step
        return Response({"date": day.isoformat(), "slots": slots})


class UpdateBookingStatusView(APIView):
    def post(self, request, pk):
        if request.user.role not in ("barber", "admin"):
            return Response({"detail": "Not allowed."}, status=403)
        booking = get_object_or_404(visible_bookings(request.user), pk=pk)
        new_status = request.data.get("status")
        allowed = {
            Booking.Status.PENDING: [Booking.Status.CONFIRMED],
            Booking.Status.CONFIRMED: [Booking.Status.COMPLETED],
        }
        if new_status not in allowed.get(booking.status, []):
            return Response(
                {"detail": f"Cannot change a {booking.status} booking to {new_status}."},
                status=400,
            )
        booking.status = new_status
        booking.save(update_fields=["status"])
        return Response(BookingSerializer(booking).data)



    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except Exception:
            import traceback
            return Response({"detail": traceback.format_exc()}, status=500)

class BookingListCreateView(generics.ListCreateAPIView):
    serializer_class = BookingSerializer

    def get_queryset(self):
        return visible_bookings(self.request.user)

    def perform_create(self, serializer):
        serializer.save(customer=self.request.user)

    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except Exception:
            import traceback
            return Response({"detail": traceback.format_exc()}, status=500)


class OpenBookingsView(generics.ListAPIView):
    serializer_class = BookingSerializer

    def get_queryset(self):
        if self.request.user.role not in ("barber", "admin"):
            return Booking.objects.none()
        return (
            Booking.objects.filter(status=Booking.Status.PENDING, is_deleted=False)
            .distinct()
            .select_related("service", "customer")
        )