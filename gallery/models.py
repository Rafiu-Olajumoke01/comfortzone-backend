from django.conf import settings
from django.db import models


class GalleryImage(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    title = models.CharField(max_length=100)
    image = models.ImageField(upload_to="gallery/")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # New: who uploaded it, and whether the admin has approved it.
    # Existing images become "approved", so nothing on the site disappears.
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="gallery_uploads",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.APPROVED)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title