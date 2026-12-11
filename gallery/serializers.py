from rest_framework import serializers

from .models import GalleryImage


class GalleryImageSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = GalleryImage
        fields = (
            "id",
            "title",
            "image",
            "is_active",
            "status",
            "uploaded_by_name",
            "created_at",
        )
        read_only_fields = ("uploaded_by_name", "created_at")

    def get_uploaded_by_name(self, obj):
        user = obj.uploaded_by
        if not user:
            return ""
        return user.get_full_name() or user.username


class BarberGalleryUploadSerializer(GalleryImageSerializer):
    """A barber can only set the title and the picture. Status is always pending."""

    class Meta(GalleryImageSerializer.Meta):
        read_only_fields = GalleryImageSerializer.Meta.read_only_fields + ("is_active", "status")

    def validate_image(self, value):
        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("Picture must be under 5MB.")
        if not (value.content_type or "").startswith("image/"):
            raise serializers.ValidationError("Upload an image file.")
        return value