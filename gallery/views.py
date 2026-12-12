from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny

from barbers.views import IsBarber
from services.views import IsAdmin

from .models import GalleryImage
from .serializers import BarberGalleryUploadSerializer, GalleryImageSerializer


class GalleryListView(generics.ListAPIView):
    """What the public Gallery page shows: approved and active pictures only."""

    queryset = GalleryImage.objects.filter(is_active=True, status=GalleryImage.Status.APPROVED)
    serializer_class = GalleryImageSerializer
    permission_classes = [AllowAny]


class AdminGalleryListCreateView(generics.ListCreateAPIView):
    serializer_class = GalleryImageSerializer
    permission_classes = [IsAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        qs = GalleryImage.objects.select_related("uploaded_by")
        status = self.request.query_params.get("status")
        return qs.filter(status=status) if status else qs

    def perform_create(self, serializer):
        # Pictures the admin adds go live straight away. is_active is set here on purpose:
        # a form upload leaves the box out, and DRF would read that as False.
        serializer.save(
            uploaded_by=self.request.user,
            status=GalleryImage.Status.APPROVED,
            is_active=True,
        )


class AdminGalleryDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = GalleryImage.objects.select_related("uploaded_by")
    serializer_class = GalleryImageSerializer
    permission_classes = [IsAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def perform_update(self, serializer):
        # Approving makes it visible; rejecting hides it.
        status = serializer.validated_data.get("status")
        if status == GalleryImage.Status.APPROVED:
            serializer.save(is_active=True)
        elif status == GalleryImage.Status.REJECTED:
            serializer.save(is_active=False)
        else:
            serializer.save()


class BarberGalleryListCreateView(generics.ListCreateAPIView):
    """A barber sees only his own uploads, and adds new ones. New ones wait for the admin."""

    serializer_class = BarberGalleryUploadSerializer
    permission_classes = [IsBarber]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return GalleryImage.objects.filter(uploaded_by=self.request.user)

    def perform_create(self, serializer):
        serializer.save(
            uploaded_by=self.request.user,
            status=GalleryImage.Status.PENDING,
            is_active=False,
        )


class BarberGalleryDetailView(generics.RetrieveDestroyAPIView):
    """A barber can remove his own picture while it is still waiting or rejected."""

    serializer_class = BarberGalleryUploadSerializer
    permission_classes = [IsBarber]

    def get_queryset(self):
        return GalleryImage.objects.filter(uploaded_by=self.request.user)

    def perform_destroy(self, instance):
        if instance.status == GalleryImage.Status.APPROVED:
            raise PermissionDenied("This picture is live. Ask the admin to remove it.")
        instance.delete()