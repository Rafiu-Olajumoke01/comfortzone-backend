from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

from .hours import clock_label, opening_hours
from .models import Booking


class BookingSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)
    customer_name = serializers.SerializerMethodField()
    is_paid = serializers.SerializerMethodField()
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    service_price = serializers.DecimalField(
        source="service.price", max_digits=10, decimal_places=2, read_only=True
    )

    class Meta:
        model = Booking
        fields = (
            "id", "customer_name", "customer_phone", "service",
            "service_name", "service_price",
            "date", "start_time", "end_time", "status", "is_paid", "notes", "created_at",
        )
        read_only_fields = ("id", "end_time", "status", "created_at")

    def get_customer_name(self, obj):
        return obj.customer.get_full_name() or obj.customer.username

    def get_is_paid(self, obj):
        return obj.payments.filter(status="success").exists()

    def validate_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Date cannot be in the past.")
        return value

    def validate_service(self, value):
        if not value.is_active:
            raise serializers.ValidationError("This service is not available.")
        return value

    def validate(self, attrs):
        date = attrs["date"]
        start = attrs["start_time"]
        service = attrs["service"]

        end_dt = datetime.combine(date, start) + timedelta(minutes=service.duration_minutes)
        if end_dt.date() != date:
            raise serializers.ValidationError("Booking must end on the same day it starts.")
        end = end_dt.time()

        open_at, close_at = opening_hours(date)

        now = timezone.localtime()
        if date == now.date() and now.time() >= close_at:
            raise serializers.ValidationError("We are closed for today. Please come back tomorrow.")

        if start < open_at or end > close_at:
            raise serializers.ValidationError(
                f"We are open {clock_label(open_at)} to {clock_label(close_at)} that day."
            )

        if date == now.date() and start <= now.time():
            raise serializers.ValidationError(
                "That time has already passed today. Please choose a later time."
            )

        attrs["end_time"] = end
        return attrs