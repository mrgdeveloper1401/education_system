from django.db import models

from apps.core_app.models import CreateMixin, UpdateMixin, SoftDeleteMixin
from apps.course_app.models import Course, CourseTypeModel


class CourseSignUp(CreateMixin, UpdateMixin, SoftDeleteMixin):
    # course = models.ForeignKey(
    #     Course, on_delete=models.DO_NOTHING, related_name="course_signup_one"
    # )
    # TODO, when clean migration remove this field
    course_type = models.ForeignKey(
        CourseTypeModel,
        on_delete=models.DO_NOTHING,
        related_name="course_signup",
        null=True,
    )
    mobile_phone = models.CharField(max_length=15)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    have_account = models.BooleanField(default=False)

    class Meta:
        db_table = "signup_course"


class Order(CreateMixin, UpdateMixin, SoftDeleteMixin):
    course = models.ForeignKey(
        Course, on_delete=models.DO_NOTHING, related_name="orders"
    )
    price = models.FloatField()
    mobile_phone = models.CharField(max_length=15)

    class Meta:
        db_table = "order"
