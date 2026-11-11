# TODO, remove adrf and edit otp
import jwt
from decouple import config
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.utils.crypto import get_random_string
from django_filters.rest_framework.backends import DjangoFilterBackend
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated, SAFE_METHODS, IsAdminUser
from rest_framework.response import Response
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED
from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.generics import get_object_or_404
from rest_framework.filters import SearchFilter
from rest_framework import viewsets, status, generics, response
from django.conf import settings
from rest_framework.validators import ValidationError
from drf_spectacular.utils import extend_schema, OpenApiParameter


from apps.account_app.tasks import send_otp_sms_task
from apps.account_app.models import (
    User,
    State,
    City,
    Student,
    Coach,
    Ticket,
    TicketRoom,
    BestStudent,
    PrivateNotification,
    Invitation,
)
from base.settings import SIMPLE_JWT
from base.utils.config import generate_otp_code, get_client_ip
from base.utils.filters import UserFilter
from base.utils.pagination import StudentCoachTicketPagination
from base.utils.permissions import NotAuthenticate
from apps.subscription_app.models import Subscription
from .filters import TicketRoomFilter
from .pagination import UserPagination, CityPagination, BestStudentPagination
from .permissions import TicketRoomPermission
from . import serializers
from .utils import get_token_for_user
from ..course.paginations import CommonPagination
from ...utils.throttles import OTPRequestThrottle

OTP_TEMPLATE_ID = config(
    "SMS_IR_OTP_TEMPLATE_ID", cast=int
)  # TODO, move into config file
FORGET_TEMPLATE_ID = config(
    "SMS_IR_FORGET_TEMPLATE_ID", cast=int
)  # TODO, move into config file


class UserLoginApiView(APIView):
    # TODO, better query api
    serializer_class = serializers.UserLoginSerializer
    permission_classes = (NotAuthenticate,)

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        # get data
        validated_data = serializer.validated_data

        # authenticate user
        user = validated_data.get("user")
        if user:
            if user.is_active:
                data = get_token_for_user(user)

                # get subscription
                subscription = Subscription.objects.filter(user_id=user.id).last()

                data = {
                    "data": data,
                    "is_staff": user.is_staff,
                    "is_coach": user.is_coach,
                    "full_name": user.get_full_name,
                    "subscription": {
                        "id": subscription.id,
                        "created_at": subscription.created_at,
                        "end_date": subscription.end_date,
                        "course_id": subscription.course_id,
                    }
                    if subscription
                    else None,
                }
            else:
                return Response(
                    {"message": "this account is not active!"},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            return Response(
                {"message": "invalid username or password"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(data)


class UserViewSet(viewsets.ModelViewSet):
    serializer_class = serializers.UserSerializer
    permission_classes = (IsAuthenticated,)
    pagination_class = UserPagination
    filter_backends = (DjangoFilterBackend, SearchFilter)
    filterset_fields = ("is_staff", "gender", "is_active")
    filterset_class = UserFilter

    def get_permissions(self):
        if self.request.method == "POST":
            self.permission_classes = (IsAdminUser,)
        return super().get_permissions()

    def get_queryset(self):
        query = User.objects.select_related("state", "city").order_by("-id")

        if self.request.user.is_staff:
            return query
        else:
            return query.filter(id=self.request.user.id)

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return serializers.UpdateUserSerializer
        return super().get_serializer_class()


class BaseApiView(APIView):
    model = None
    serializer_class = None
    pagination_class = CityPagination

    def get_object(self, pk):
        return get_object_or_404(self.model, pk=pk)

    def get(self, request, *args, **kwargs):
        if "pk" in self.kwargs:
            instance = self.get_object(pk=self.kwargs["pk"])
            serializer = self.serializer_class(instance)
            return Response(serializer.data, status=HTTP_200_OK)
        queryset = self.model
        paginator = self.pagination_class()
        paginator_queryset = paginator.paginate_queryset(queryset, request)
        serializer = self.serializer_class(paginator_queryset, many=True)
        return paginator.get_paginated_response(serializer.data)


class StateApiView(APIView):
    # TODO, cache api
    serializer_class = serializers.StateSerializer
    queryset = State.objects.all

    def get(self, request, *args, **kwargs):
        serializer = self.serializer_class(self.queryset(), many=True)
        return Response(serializer.data, status=HTTP_200_OK)


class CityApiView(BaseApiView):
    # TODO, edit api and cache api
    model = City.objects.select_related("state").only("state", "city")
    serializer_class = serializers.CitySerializer


class StateCitiesGenericView(ListAPIView):
    serializer_class = serializers.CitySerializer

    def get_queryset(self):
        return (
            City.objects.filter(state_id=self.kwargs["pk"])
            .select_related("state")
            .order_by("city")
        )


class ChangePasswordApiView(APIView):
    serializer_class = serializers.ChangePasswordSerializer
    permission_classes = (IsAuthenticated,)

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data

        new_password = validated_data.get("new_password")
        old_password = validated_data.get("old_password")
        confirm_password = validated_data.get("confirm_password")

        if new_password != confirm_password:
            raise ValidationError({"message": "پسورد ها با هم برابر نیستند"})
        if not request.user.check_password(old_password):
            raise ValidationError({"message": "پسورد فعلی شما صحیح نیست"})

        request.user.set_password(new_password)
        request.user.save(update_fields=["password", "updated_at"])

        return Response(serializer.data, status=HTTP_200_OK)


class ForgetPasswordApiView(APIView):
    serializer_class = serializers.ForgetPasswordSerializer
    permission_classes = (NotAuthenticate,)

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        # get mobile phone and otp_code in data
        mobile_phone = serializer.validated_data["mobile_phone"]

        # generate code
        code = generate_otp_code()

        # get ip address
        user_ip = get_client_ip(request)

        # check user exists
        user = User.objects.filter(mobile_phone=mobile_phone).only(
            "mobile_phone", "is_active"
        )
        get_user = user.first()  # get user object

        if not user.exists():
            raise ValidationError(
                {"detail": "phone number dose not exits please signup"},
                code="user_not_exist",
            )
        if not get_user.is_active:
            raise ValidationError(
                {"detail": "you account is ban!"}, code="account_not_active"
            )
        else:
            cache_key = f"forget_{get_user.mobile_phone}_{code}_{user_ip}"
            cache.set(cache_key, code, timeout=120)
            send_otp_sms_task.delay(
                get_user.mobile_phone, code, "CODE", FORGET_TEMPLATE_ID
            )
            return Response({"message": "code sent"}, status=HTTP_200_OK)


class ConfirmForgetPasswordApiView(APIView):
    serializer_class = serializers.ConfirmForgetPasswordSerializer
    permission_classes = (NotAuthenticate,)

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        code = serializer.validated_data["code"]
        password = serializer.validated_data["confirm_password"]
        user_ip = get_client_ip(request)
        mobile_phone = serializer.validated_data["mobile_phone"]

        cache_key = f"forget_{mobile_phone}_{code}_{user_ip}"
        get_cache_key = cache.get(cache_key)
        if not get_cache_key:
            raise ValidationError({"message": "otp is invalid or expired"})
        else:
            user = (
                User.objects.filter(mobile_phone=mobile_phone)
                .only("mobile_phone", "password", "is_active")
                .first()
            )

            if not user:
                raise ValidationError({"message": "user dose not exits"})
            if not user.is_active:
                raise ValidationError(
                    {"detail": "you account is ban!"}, code="account_not_active"
                )
            else:
                user.set_password(password)
                user.save(update_fields=["password", "updated_at"])
                cache.delete(cache_key)
                return Response(
                    {"message": "password successfully change"}, status=HTTP_200_OK
                )


class StudentViewSet(ModelViewSet):
    queryset = Student.objects.all()
    serializer_class = serializers.StudentSerializer
    pagination_class = StudentCoachTicketPagination


class CoachViewSet(ModelViewSet):
    queryset = Coach.objects.all()
    serializer_class = serializers.CoachSerializer
    pagination_class = StudentCoachTicketPagination


class TicketRoomViewSet(ModelViewSet):
    """
    filter query --> ?is_close=false or is_close=true
    """

    permission_classes = (IsAuthenticated,)
    pagination_class = CommonPagination
    serializer_class = serializers.TickerRoomSerializer
    filterset_class = TicketRoomFilter
    filter_backends = (DjangoFilterBackend,)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="close", description="return all ticket room is close yes or no"
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        room = TicketRoom.objects.filter(is_active=True).only(
            "id", "title_room", "is_close", "created_at", "subject_room"
        ).order_by("id")

        if self.request.user.is_staff is False:
            room = room.filter(user=self.request.user)

        # room_close = self.request.query_params.get("close")
        #
        # if room_close:
        #     room = room.filter(is_close=room_close)

        return room


class TicketChatViewSet(ModelViewSet):
    (
        """
    send ticket user to admin
    """
        ""
    )

    # TODO, better query for create ticket
    permission_classes = (TicketRoomPermission,)
    serializer_class = serializers.TicketSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["room_pk"] = self.kwargs["ticket_room_pk"]
        return context

    def get_queryset(self):
        ticket = (
            Ticket.objects.filter(
                room_id=self.kwargs["ticket_room_pk"],
                is_publish=True,
                room__is_active=True,
            )
            .only(
                "ticket_body",
                "ticket_file",
                "created_at",
                "sender__first_name",
                "sender__last_name",
                "depth",
                "path",
                "numchild",
                "reply__first_name",
                "reply__last_name",
                "reply__mobile_phone",
            )
            .select_related("sender", "reply")
        )

        user = self.request.user

        if hasattr(user, "student"):
            ticket = ticket.filter(sender=user)

        if hasattr(user, "coach") and not user.is_staff:
            ticket = ticket.filter(sender=user)

        if hasattr(user, "coach") and user.is_staff:
            ticket = ticket

        return ticket


class BestStudentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.ListBestStudentSerializer
    pagination_class = BestStudentPagination

    def get_queryset(self):
        return (
            BestStudent.objects.filter(is_publish=True)
            .only("student", "description", "student_image", "attributes")
            .order_by("-id")
        )


class ValidateTokenApiView(APIView):
    serializer_class = serializers.ValidateTokenSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = serializer.validated_data["token"]
            payload = jwt.decode(
                token,
                settings.SIMPLE_JWT.get("SIGNING_KEY") or settings.SECRET_KEY,
                algorithms=settings.SIMPLE_JWT.get("ALGORITHM") or "HS256",
            )
            return Response(payload)
        except jwt.ExpiredSignatureError:
            raise ValidationError("Token has expired")
        except jwt.InvalidTokenError:
            raise ValidationError("Invalid token")
        else:
            response.data = "valid token"
            response.status_code = HTTP_200_OK
            return response


class UserNotificationViewSet(viewsets.ModelViewSet):
    """
    for filter notification \n
    you can use \n
    ?read=True \n
    ?read=False
    ?title=xyz
    """

    pagination_class = CommonPagination

    def get_queryset(self):
        return (
            PrivateNotification.objects.filter(user=self.request.user)
            .only(
                "body",
                "is_read",
                "created_at",
                "title",
                "user__first_name",
                "user__last_name",
                "notification_type",
                "char_link",
            )
            .select_related("user")
            .order_by("-id")
        )

    def get_permissions(self):
        if self.request.method in SAFE_METHODS or self.request.method == "PATCH":
            self.permission_classes = (IsAuthenticated,)
        else:
            self.permission_classes = (IsAdminUser,)
        return super().get_permissions()

    def filter_queryset(self, queryset):
        is_read = self.request.query_params.get("read", None)
        title = self.request.query_params.get("title", None)

        if is_read and title:
            queryset = queryset.filter(is_read=is_read, title__icontains=title)
        if is_read:
            queryset = queryset.filter(is_read=is_read)
        if title:
            queryset = queryset.filter(title__icontains=title)
        return queryset

    def get_serializer_class(self):
        if self.request.method in SAFE_METHODS:
            return serializers.UserNotificationSerializer
        elif self.action == "partial_update":
            return serializers.PatchUserNotificationSerializer
        else:
            return serializers.CreateUserNotificationSerializer


class RequestPhoneView(APIView):
    """
    درخواست کد اعتبار سنجی اگر کاربر وجود نداشته باشید کابر رو به همراه پسورد رندوم ان را میسازد
    """

    serializer_class = serializers.RequestPhoneSerializer
    permission_classes = (NotAuthenticate,)
    throttle_classes = (OTPRequestThrottle,)

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        # get phone by serializer
        phone = serializer.validated_data["mobile_phone"]

        # generate random password
        random_string = get_random_string(16)

        # generate code
        code = generate_otp_code()

        # get ip address
        user_ip = get_client_ip(request)

        # get user
        user = User.objects.filter(mobile_phone=phone).only("mobile_phone").first()
        if user:
            # set cache
            cache_key = f"otp_{phone}_{code}_{user_ip}"
            cache.set(cache_key, code, timeout=120)
            # send otp sms
            send_otp_sms_task.delay(phone, code, "CODE", OTP_TEMPLATE_ID)
        else:
            # hash password
            hash_password = make_password(password=random_string)
            # create user
            User.objects.create_user(mobile_phone=phone, password=hash_password)
            # set cache
            cache_key = f"{phone}:{code}_{user_ip}"
            cache.set(cache_key, code, timeout=120)
            # send otp sms
            send_otp_sms_task.delay(phone, code, "CODE", OTP_TEMPLATE_ID)

        return Response({"status": True, "message": "code send"})


class RequestOtpVerifyView(APIView):
    """
    تایید کد اعتبار سنجی برای ورود به حساب
    """

    serializer_class = serializers.RequestPhoneVerifySerializer
    permission_classes = (NotAuthenticate,)

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(
            data={
                "data": data["data"],
                "is_staff": bool(data["is_staff"]),
                "is_coach": bool(data["is_coach"]),
                "full_name": data["full_name"],
                "subscription": data["subscription"],
            },
            status=HTTP_201_CREATED,
        )


class InvitationView(generics.ListAPIView):
    """
    pagination --> 20 item
    لیست کاربران دعوت شده توسط شما
    """

    serializer_class = serializers.InvitationSerializer
    permission_classes = (IsAuthenticated,)
    pagination_class = CommonPagination

    def get_queryset(self):
        return (
            Invitation.objects.filter(from_user_id=self.request.user.id)
            .select_related("to_user")
            .only(
                "to_user__first_name",
                "to_user__last_name",
                "created_at",
            )
            .order_by("-id")
        )
