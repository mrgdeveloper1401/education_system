from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.account_app.models import PrivateNotification, User, Invitation
from .enums import SendFileChoices
from .models import (
    StudentAccessSection,
    SendSectionFile,
    CallLessonCourse,
    StudentEnrollment,
    StudentSectionScore,
    SignupCourse,
    Section,
)


@receiver(post_save, sender=SendSectionFile)
def next_section_access(sender, instance, **kwargs):
    """دسترسی به سکشن بعدی به صورت اصولی و بدون اتکا به id+1"""

    def _handle_next_section():
        # بررسی وضعیت قبولی (با احتساب مساوی ۶۰)
        if (
            instance.send_file_status == SendFileChoices.accepted
            and instance.score is not None
            and instance.score >= 60
        ):
            current_section = instance.section_file.section

            # ۱. پیدا کردن سکشن بعدی در همان درس
            # نکته: اگر فیلد order_number یا created_at داری از آن استفاده کن، در غیر این صورت بر اساس id
            next_section = (
                Section.objects.filter(
                    course_id=current_section.course_id,
                    is_publish=True,
                    id__gt=current_section.id,
                )
                .order_by("id")
                .first()
            )

            # ۲. اگر سکشن بعدی وجود دارد، دسترسی را باز کن
            if next_section:
                StudentAccessSection.objects.update_or_create(
                    student_id=instance.student_id,
                    section_id=next_section.id,
                    defaults={"is_access": True},
                )

    transaction.on_commit(_handle_next_section)


@receiver(post_save, sender=SendSectionFile)
def create_student_section_score(sender, instance, **kwargs):
    def _handle_section_score():
        if instance.score and instance.score >= 60:
            score = StudentSectionScore.objects.filter(
                student_id=instance.student_id,
                section_id=instance.section_file.section_id,
            )
            if score:
                score.update(score=instance.score)
            else:
                StudentSectionScore.objects.create(
                    student_id=instance.student_id,
                    section_id=instance.section_file.section_id,
                    score=instance.score,
                )

    transaction.on_commit(_handle_section_score)


@receiver(post_save, sender=CallLessonCourse)
def create_admin_notification_when_cancel_student(sender, instance, created, **kwargs):
    def _handle_notification():
        if instance.cancellation_alert:
            admin_user = User.objects.filter(is_staff=True).only(
                "is_staff", "mobile_phone"
            )
            lst = [
                PrivateNotification(
                    user=i,
                    title="cancel student",
                    body="یکی از دانش اموزان در خواست انصرافی رو داده هست",
                    notification_type="cancel signup student",
                )
                for i in admin_user
            ]

            if lst:
                PrivateNotification.objects.bulk_create(
                    lst, ignore_conflicts=True, batch_size=300
                )

    transaction.on_commit(_handle_notification)


@receiver(post_save, sender=StudentEnrollment)
def access_student_access_section(sender, instance, created, **kwargs):
    def _handle_student_access():
        if created:
            lesson_course_sections = instance.lesson_course.course.sections.filter(
                is_publish=True
            )
            # print(lesson_course_sections)
            create_student_access_section = []

            for i in lesson_course_sections:
                if not StudentAccessSection.objects.filter(
                    student_id=instance.student_id, section_id=i.id
                ).exists():
                    create_student_access_section.append(
                        StudentAccessSection(
                            student_id=instance.student_id,
                            section_id=i.id,
                        )
                    )

            if create_student_access_section:
                create_student_access_section[0].is_access = True
                StudentAccessSection.objects.bulk_create(
                    create_student_access_section, batch_size=300, ignore_conflicts=True
                )

    transaction.on_commit(_handle_student_access)


@receiver(post_save, sender=SignupCourse)
def create_user_after_signup_course(sender, instance, created, **kwargs):
    def _handle_signup_course():
        if created:
            # get user
            user = User.objects.filter(mobile_phone=instance.phone_number).only(
                "mobile_phone"
            )

            if not user:
                # create user
                user = User.objects.create_user(
                    mobile_phone=instance.phone_number,
                )

                # get referral code
                referral_code = instance.referral_code
                if referral_code:
                    # get user
                    user_referral = User.objects.filter(
                        referral_code=referral_code
                    ).only("referral_code", "mobile_phone")

                    if user_referral:
                        Invitation.objects.create(
                            from_user_id=user_referral.first().id,
                            to_user_id=user.id,
                        )

    transaction.on_commit(_handle_signup_course)


@receiver(post_save, sender=Section)
def access_all_student(sender, instance, created, **kwargs):
    def _handle_access_all_student():
        if created:
            all_students = StudentAccessSection.objects.values_list(
                "student_id", flat=True
            ).distinct()
            lst = [
                StudentAccessSection(
                    section_id=instance.id,
                    student_id=std,
                    is_access=False,
                )
                for std in all_students
            ]
            StudentAccessSection.objects.bulk_create(
                lst, ignore_conflicts=True, batch_size=300
            )

    transaction.on_commit(_handle_access_all_student)
