from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from .models import ApplicationPhoto, Barber, BarberApplication, JobApplication

User = get_user_model()


def create_barber_account(*, first_name, last_name="", email, phone="", password):
    """One place that makes a barber: the login (User) AND the Barber profile.

    The public booking page lists the Barber table and the barber's own
    profile endpoint reads it, so a User without a Barber row is half a barber.
    get_or_create keeps this safe if a signal already made the profile.
    """
    user = User(
        username=email,
        email=email,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        role=User.Role.BARBER,
    )
    user.set_password(password)
    user.save()
    Barber.objects.get_or_create(user=user)
    return user


class BarberSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)

    class Meta:
        model = Barber
        fields = ("id", "first_name", "last_name", "bio", "photo", "is_active")
        read_only_fields = ("id", "is_active")


class BarberProfileSerializer(BarberSerializer):
    """For the barber themselves and for the admin. Never use on the public list:
    it carries email and phone."""

    email = serializers.EmailField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)

    class Meta(BarberSerializer.Meta):
        fields = ("id", "first_name", "last_name", "email", "phone", "bio", "photo", "is_active")

    def validate_bio(self, value):
        if len(value) > 500:
            raise serializers.ValidationError("Keep your bio under 500 characters.")
        return value

    def validate_photo(self, value):
        if value and value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("Photo must be under 5MB.")
        return value


class BarberCreateSerializer(serializers.Serializer):
    first_name = serializers.CharField()
    last_name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField()
    phone = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, validators=[validate_password])

    def validate_email(self, value):
        value = value.lower().strip()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        return create_barber_account(
            first_name=validated_data["first_name"],
            last_name=validated_data.get("last_name", ""),
            email=validated_data["email"],
            phone=validated_data.get("phone", ""),
            password=validated_data["password"],
        )


MAX_SPECIALTIES = 10
MAX_VIDEO_MB = 50
MAX_RESUME_MB = 5
RESUME_EXTENSIONS = (".pdf", ".doc", ".docx")
YES_NO = ["yes", "no"]


def clean_phone(value):
    digits = "".join(c for c in value if c.isdigit())
    if len(digits) < 10:
        raise serializers.ValidationError("Enter a valid phone number.")
    return value.strip()


class BarberApplicationCreateSerializer(serializers.ModelSerializer):
    # Free text now: one area of specialty per entry.
    specialties = serializers.ListField(
        child=serializers.CharField(max_length=100), min_length=1, max_length=MAX_SPECIALTIES
    )
    photos = serializers.ListField(
        child=serializers.ImageField(), min_length=3, max_length=15, write_only=True
    )
    currently_working = serializers.ChoiceField(choices=YES_NO, required=False, allow_blank=True)
    willing_to_relocate = serializers.ChoiceField(choices=YES_NO, required=False, allow_blank=True)

    class Meta:
        model = BarberApplication
        fields = (
            "id",
            "full_name",
            "phone",
            "location",
            "currently_working",
            "willing_to_relocate",
            "years_of_experience",
            "specialties",
            "photos",
            "video",
            "social_media",
        )
        read_only_fields = ("id",)

    def validate_phone(self, value):
        return clean_phone(value)

    def validate_photos(self, value):
        for photo in value:
            if photo.size > 5 * 1024 * 1024:
                raise serializers.ValidationError("Each photo must be under 5MB.")
        return value

    def validate_video(self, value):
        if value and value.size > MAX_VIDEO_MB * 1024 * 1024:
            raise serializers.ValidationError(f"Video must be under {MAX_VIDEO_MB}MB.")
        if value and not (value.content_type or "").startswith("video/"):
            raise serializers.ValidationError("Upload a video file.")
        return value

    def create(self, validated_data):
        photos = validated_data.pop("photos")
        application = BarberApplication.objects.create(**validated_data)
        ApplicationPhoto.objects.bulk_create(
            [ApplicationPhoto(application=application, image=p) for p in photos]
        )
        return application


class ApplicationPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationPhoto
        fields = ("id", "image")


class BarberApplicationAdminSerializer(serializers.ModelSerializer):
    photos = ApplicationPhotoSerializer(many=True, read_only=True)

    # Only used when approving: the login the new barber will use.
    email = serializers.EmailField(write_only=True, required=False)
    password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = BarberApplication
        fields = (
            "id",
            "full_name",
            "phone",
            "location",
            "currently_working",
            "willing_to_relocate",
            "years_of_experience",
            "specialties",
            "photos",
            "video",
            "social_media",
            "status",
            "admin_note",
            "created_at",
            "reviewed_at",
            "email",
            "password",
        )
        read_only_fields = (
            "id",
            "full_name",
            "phone",
            "location",
            "currently_working",
            "willing_to_relocate",
            "years_of_experience",
            "specialties",
            "video",
            "social_media",
            "created_at",
            "reviewed_at",
        )

    def _is_approving(self, status):
        return (
            self.instance is not None
            and status == BarberApplication.Status.APPROVED
            and self.instance.status != BarberApplication.Status.APPROVED
        )

    def validate(self, attrs):
        if not self._is_approving(attrs.get("status")):
            # Not an approval (or already approved): never create an account.
            attrs.pop("email", None)
            attrs.pop("password", None)
            return attrs

        errors = {}
        email = (attrs.get("email") or "").lower().strip()
        password = attrs.get("password")

        if not email:
            errors["email"] = "Enter the email this barber will log in with."
        elif User.objects.filter(email__iexact=email).exists():
            errors["email"] = "An account with this email already exists."

        if not password:
            errors["password"] = "Set a password for this barber."
        else:
            try:
                validate_password(password)
            except DjangoValidationError as exc:
                errors["password"] = list(exc.messages)

        if errors:
            raise serializers.ValidationError(errors)
        attrs["email"] = email
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        email = validated_data.pop("email", None)
        password = validated_data.pop("password", None)

        # Approval and barber creation succeed or fail together.
        if self._is_approving(validated_data.get("status")):
            parts = instance.full_name.strip().split()
            create_barber_account(
                first_name=parts[0] if parts else "",
                last_name=" ".join(parts[1:]),
                email=email,
                phone=instance.phone,
                password=password,
            )
        return super().update(instance, validated_data)


class JobApplicationCreateSerializer(serializers.ModelSerializer):
    """The public 'Explore opportunities' form, with a resume."""

    class Meta:
        model = JobApplication
        fields = ("id", "full_name", "phone", "role", "location", "about", "resume")
        read_only_fields = ("id",)
        # Never send the resume address back to the person who applied.
        extra_kwargs = {"resume": {"write_only": True}}

    def validate_phone(self, value):
        return clean_phone(value)

    def validate_resume(self, value):
        name = (value.name or "").lower()
        if not name.endswith(RESUME_EXTENSIONS):
            raise serializers.ValidationError("Upload your resume as a PDF or Word file.")
        if value.size > MAX_RESUME_MB * 1024 * 1024:
            raise serializers.ValidationError(f"Resume must be under {MAX_RESUME_MB}MB.")
        return value


class JobApplicationAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobApplication
        fields = (
            "id",
            "full_name",
            "phone",
            "role",
            "location",
            "about",
            "resume",
            "status",
            "admin_note",
            "created_at",
            "reviewed_at",
        )
        read_only_fields = (
            "id",
            "full_name",
            "phone",
            "role",
            "location",
            "about",
            "resume",
            "created_at",
            "reviewed_at",
        )