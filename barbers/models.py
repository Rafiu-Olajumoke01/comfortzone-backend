import os
import uuid

from django.conf import settings
from django.db import models


class Barber(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="barber_profile",
        limit_choices_to={"role": "barber"},
    )
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="barbers/", blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return str(self.user)


class BarberApplication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        MORE_INFO = "more_info", "More info requested"

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    years_of_experience = models.CharField(max_length=30)
    specialties = models.JSONField(default=list)
    video = models.FileField(upload_to="applications/videos/", blank=True)
    social_media = models.CharField(max_length=200, blank=True)

    # Answers the Careers form already asks for. They were not being saved before.
    location = models.CharField(max_length=150, blank=True)
    currently_working = models.CharField(max_length=3, blank=True)
    willing_to_relocate = models.CharField(max_length=3, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    admin_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name} ({self.status})"


class ApplicationPhoto(models.Model):
    application = models.ForeignKey(
        BarberApplication, on_delete=models.CASCADE, related_name="photos"
    )
    image = models.ImageField(upload_to="applications/photos/")


def resume_path(instance, filename):
    """Random file name, so a resume cannot be found by guessing its address."""
    ext = os.path.splitext(filename)[1].lower()
    return f"applications/resumes/{uuid.uuid4().hex}{ext}"


class JobApplication(models.Model):
    """Applications for other roles (receptionist, cleaner and so on), with a resume."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SHORTLISTED = "shortlisted", "Shortlisted"
        REJECTED = "rejected", "Rejected"

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    role = models.CharField(max_length=150)
    location = models.CharField(max_length=150)
    about = models.TextField(blank=True)
    resume = models.FileField(upload_to=resume_path)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    admin_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name}: {self.role} ({self.status})"