from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.course_app.models import Section, StudentAccessSection
from apps.course_app.models import LessonCourse

def unlock_first_section_for_student(*, student, lesson_course_id: int) -> StudentAccessSection:
    # 1. پیدا کردن اولین سکشن منتشر شده این درس (بر اساس id یا order اگر فیلدی داری)
    lesson_course = LessonCourse.objects.filter(id=lesson_course_id).only("course_id").first()
    course_id = lesson_course.course_id

    first_section = (
        Section.objects.filter(course_id=course_id, is_publish=True)
        .order_by("id")
        .first()
    )

    if not first_section:
        raise ValidationError("هیچ سکشنی برای این دوره پیدا نشد.")

    # 2. ایجاد یا آپدیت دسترسی به‌صورت امن
    with transaction.atomic():
        access, created = StudentAccessSection.objects.get_or_create(
            student=student,
            section=first_section,
            defaults={"is_access": True}
        )
        if not access.is_access:
            access.is_access = True
            access.save(update_fields=["is_access", "updated_at"])

    return access
