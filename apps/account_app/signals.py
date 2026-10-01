from time import time
from uuid import uuid4

from django.dispatch import receiver
from django.db.models.signals import post_save
from django.utils import timezone
from .models import User, Coach, Student, Ticket, PrivateNotification


@receiver(post_save, sender=User)
def create_coach(sender, instance, created, **kwargs):
    instance_number = f"s{str(timezone.now().date().year)[-2:]}{str(uuid4().int)[:8]}"
    if created:
        if instance.is_coach:
            Coach.objects.get_or_create(
                user=instance, coach_number=instance_number.replace("s", "c")
            )
        if instance.is_student:
            Student.objects.get_or_create(
                user_id=instance.id, student_number=instance_number
            )
    else:
        coach = Coach.objects.filter(user_id=instance.id).only("id")
        if instance.is_coach and not coach.exists():
            Coach.objects.create(
                user_id=instance.id, coach_number=instance_number.replace("s", "c")
            )

    if instance.is_deleted and not "del" in instance.mobile_phone:
        conv_time = int(time())
        new_mobile_phone = f"del_{instance.mobile_phone}_{conv_time}"
        print(len(new_mobile_phone))
        instance.mobile_phone = new_mobile_phone
        instance.save(
            update_fields=["mobile_phone", "updated_at", "is_deleted", "deleted_at"]
        )


@receiver(post_save, sender=Ticket)
def send_notification_when_create_ticket(sender, instance, created, **kwargs):
    if created:
        admin_users = User.objects.filter(is_staff=True, is_active=True).only(
            "is_staff", "mobile_phone", "is_active"
        )
        ticket = [
            PrivateNotification(
                user=i,
                body="یک تیکت جدید ثبت شده هست",
                notification_type="ticket",
                title="create ticket",
            )
            for i in admin_users
        ]

        if ticket:
            PrivateNotification.objects.bulk_create(
                ticket, batch_size=300, ignore_conflicts=True
            )
