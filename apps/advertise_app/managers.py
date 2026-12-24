from django.db import models
from django.utils import timezone

from apps.core_app.managers import SoftDeleteQuerySet


class SoftQuerySet(SoftDeleteQuerySet):
    def available(self):
        return self.filter(date__gte=timezone.now())


class PublishSlotManager(models.Manager):
    def get_queryset(self):
        return SoftQuerySet(self.model, using=self._db).active().available()
