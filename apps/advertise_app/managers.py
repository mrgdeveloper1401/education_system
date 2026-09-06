from django.db import models
from django.db.models import Q
from django.utils import timezone


class PublishSlotManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(date__gte=timezone.now()).filter(Q(is_deleted=False) | Q(is_deleted__isnull=True))
