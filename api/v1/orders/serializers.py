from datetime import timedelta

from decouple import config
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string
from rest_framework import serializers, exceptions

from apps.account_app.tasks import send_otp_sms_task
from apps.account_app.models import User
from apps.course_app.models import Course, CourseTypeModel
from apps.order_app.models import Order, CourseSignUp
from apps.order_app.tasks import send_successfully_signup_task, process_referral
from base.utils.config import generate_otp_code, get_client_ip
from apps.subscription_app.models import Subscription


# TODO, move into config file
OTP_TEMPLATE_ID = config("SMS_IR_OTP_TEMPLATE_ID", cast=int)
COURSE_SIGNUP_TEMPLATE_ID = config("SMS_IR_COURSE_SIGNUP_TEMPLATE_ID", cast=int)


class OrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ("course", "price", "mobile_phone")


class CourseSignUpSerializer(serializers.ModelSerializer):
    course = serializers.PrimaryKeyRelatedField(
        queryset=Course.objects.only("course_name")
    )
    referral_code = serializers.CharField(required=False)

    class Meta:
        model = CourseSignUp
        fields = (
            "course",
            "mobile_phone",
            "first_name",
            "last_name",
            "have_account",
            "referral_code",
        )
        read_only_fields = ("have_account",)

    def validate(self, attrs):
        mobile_phone = attrs.get("mobile_phone")
        course_id = attrs.get("course").id

        # check register user in course_signup
        if CourseSignUp.objects.filter(
            mobile_phone=mobile_phone, course_id=course_id
        ).exists():
            raise exceptions.ValidationError("you have already registered")
        return attrs

    def create(self, validated_data):
        # get referral_code
        referral_code = validated_data.pop("referral_code", None)

        # get data mobile_phone
        mobile_phone = validated_data["mobile_phone"]

        # get user
        get_user = (
            User.objects.filter(mobile_phone=mobile_phone)
            .only("mobile_phone", "first_name", "last_name")
            .first()
        )

        # check user exits
        if not get_user:
            # create user
            user = User.objects.create_user(
                mobile_phone=mobile_phone,
                password=get_random_string(8),
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
            )

            get_user = user

            # send sms (phone and password) for successfully signup
            send_successfully_signup_task.delay(
                phone=user.mobile_phone,
                template_id=COURSE_SIGNUP_TEMPLATE_ID,
                template_name="FULL_NAME",
                full_name=user.get_full_name,
            )

        else:
            # generate code
            import ipdb;ipdb.set_trace()
            code = generate_otp_code()
            user_ip = get_client_ip(self.context["request"])
            cache_key = f"otp_{get_user.mobile_phone}_{code}_{user_ip}"
            cache.set(cache_key, code, timeout=120)

            # send sms otp
            send_otp_sms_task.delay(
                get_user.mobile_phone, code, "CODE", OTP_TEMPLATE_ID
            )

            # set have account
            validated_data["have_account"] = True

        # if referral_code is exiting, do task
        if referral_code:
            process_referral.delay(
                referral_code=referral_code, mobile_phone=mobile_phone
            )

        # create subscription
        with transaction.atomic():
            course_id = validated_data.get("course").id

            course_type = (
                CourseTypeModel.objects.filter(course_id=course_id)
                .values("price", "amount", "plan_type", "id")
                .first()
            )
            if not course_type:
                raise exceptions.NotFound('crud course type not found')

            amount = course_type.get("amount")
            plan_type = course_type.get("plan_type")
            course_type_id = course_type.get("id")

            Subscription.objects.create(
                user_id=get_user.id,
                course_id=course_id,
                price=course_type.get("price"),
                end_date=self._calc_end_date(amount=amount, plan_type=plan_type),
                crud_course_type_id=course_type_id
            )

        # return data
        return CourseSignUp.objects.create(**validated_data)

    def _calc_end_date(self, amount, plan_type):
        end_date = timezone.now()

        if plan_type == 'month':
            end_date += timedelta(days=amount * 30)
        elif plan_type == 'year':
            end_date += timedelta(days=amount * 365)
        else:
            end_date += timedelta(days=amount)

        return end_date
