import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.models import Invite, User
from apps.accounts.serializers import (
    AcceptInviteSerializer,
    AuditLogSerializer,
    CompanySerializer,
    CustomTokenObtainPairSerializer,
    InviteCreateSerializer,
    InviteSerializer,
    LogoutSerializer,
    SignupSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from apps.core.audit import record_audit
from apps.core.exceptions import InvalidTokenError
from apps.core.mixins import TenantViewSetMixin
from apps.core.models import AuditLog
from apps.core.permissions import IsAdmin, IsAdminOrManager, IsSameTenantObject, IsTenantMember

logger = logging.getLogger(__name__)


class SignupView(APIView):
    """Create a new tenant company and its initial Admin user."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(request=SignupSerializer, tags=["Auth"])
    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = serializer.save()
        user = result["user"]
        record_audit(
            company=user.company,
            actor=user,
            action=AuditLog.Action.TENANT_SETTINGS_UPDATED,
            entity_type="Company",
            entity_id=user.company_id,
            summary=f"Company '{user.company.name}' created by {user.email}",
        )
        return Response(
            {
                "access": result["access"],
                "refresh": result["refresh"],
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    """Obtain JWT access & refresh tokens with company and role claims."""

    permission_classes = [AllowAny]
    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class RefreshView(TokenRefreshView):
    """Rotate refresh token and issue a new access token."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class LogoutView(APIView):
    """Blacklist the provided refresh token."""

    permission_classes = [IsTenantMember]

    @extend_schema(request=LogoutSerializer, tags=["Auth"])
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """Return the authenticated user's profile and company details."""

    permission_classes = [IsTenantMember]

    @extend_schema(responses=UserSerializer, tags=["Auth"])
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class TenantSettingsView(APIView):
    """Read company settings (any member) or update them (Admin only)."""

    def get_permissions(self):
        if self.request.method in {"PATCH", "PUT"}:
            return [IsAdmin(), IsSameTenantObject()]
        return [IsTenantMember(), IsSameTenantObject()]

    @extend_schema(responses=CompanySerializer, tags=["Tenant"])
    def get(self, request):
        company = request.user.company
        self.check_object_permissions(request, company)
        return Response(CompanySerializer(company).data)

    @extend_schema(request=CompanySerializer, responses=CompanySerializer, tags=["Tenant"])
    def patch(self, request):
        company = request.user.company
        self.check_object_permissions(request, company)
        old_allow_neg = company.allow_negative_stock
        old_name = company.name
        serializer = CompanySerializer(company, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(
            company=company,
            actor=request.user,
            action=AuditLog.Action.TENANT_SETTINGS_UPDATED,
            entity_type="Company",
            entity_id=company.id,
            summary=f"Tenant settings updated by {request.user.email}",
            metadata={
                "before": {"name": old_name, "allow_negative_stock": old_allow_neg},
                "after": {
                    "name": company.name,
                    "allow_negative_stock": company.allow_negative_stock,
                },
            },
        )
        return Response(serializer.data)


class InviteValidateView(APIView):
    """Validate an invitation token before rendering the accept-invite form."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(
        parameters=[OpenApiParameter("token", str, required=True)],
        tags=["Auth"],
    )
    def get(self, request):
        raw_token = request.query_params.get("token", "").strip()
        if not raw_token:
            raise InvalidTokenError("Invite token is required.")
        token_hash = Invite.hash_token(raw_token)
        invite = Invite.objects.select_related("company").filter(token_hash=token_hash).first()
        if not invite or not invite.is_valid:
            raise InvalidTokenError("This invitation link is invalid, expired, or already used.")
        return Response(
            {
                "email": invite.email,
                "role": invite.role,
                "company_name": invite.company.name,
                "expires_at": invite.expires_at,
            }
        )


class AcceptInviteView(APIView):
    """Accept an invitation token and create the invited user inside the target company."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(request=AcceptInviteSerializer, tags=["Auth"])
    @transaction.atomic
    def post(self, request):
        serializer = AcceptInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_token = serializer.validated_data["token"].strip()
        token_hash = Invite.hash_token(raw_token)

        invite = (
            Invite.objects.select_for_update()
            .select_related("company")
            .filter(token_hash=token_hash)
            .first()
        )
        if not invite or not invite.is_valid:
            raise InvalidTokenError("This invitation link is invalid, expired, or already used.")
        if User.objects.filter(email=invite.email).exists():
            raise InvalidTokenError("An account with this email already exists.")

        user = User.objects.create_user(
            company=invite.company,
            email=invite.email,
            full_name=serializer.validated_data["full_name"].strip(),
            password=serializer.validated_data["password"],
            role=invite.role,
        )
        invite.accepted_at = timezone.now()
        invite.save(update_fields=["accepted_at", "updated_at"])

        record_audit(
            company=invite.company,
            actor=user,
            action=AuditLog.Action.INVITE_ACCEPTED,
            entity_type="User",
            entity_id=user.id,
            summary=f"{user.email} accepted invite as {user.role}",
            metadata={"invite_id": str(invite.id), "role": user.role},
        )

        refresh = RefreshToken.for_user(user)
        refresh["company_id"] = str(user.company_id)
        refresh["role"] = user.role
        refresh["email"] = user.email
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class UserViewSet(
    TenantViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Admin-only management of users within the current company."""

    queryset = User.objects.select_related("company").all()
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["role", "is_active"]
    search_fields = ["email", "full_name"]
    ordering_fields = ["full_name", "email", "role", "created_at"]
    ordering = ["full_name"]
    http_method_names = ["get", "patch", "post", "delete", "head", "options"]

    def get_serializer_class(self):
        if self.action in {"partial_update", "update"}:
            return UserUpdateSerializer
        return UserSerializer

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        old_role = instance.role
        old_active = instance.is_active
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        if user.role != old_role:
            record_audit(
                company=request.user.company,
                actor=request.user,
                action=AuditLog.Action.USER_ROLE_CHANGED,
                entity_type="User",
                entity_id=user.id,
                summary=f"Changed role of {user.email} from {old_role} to {user.role}",
                metadata={"before": old_role, "after": user.role},
            )
        if user.is_active != old_active:
            state = "activated" if user.is_active else "deactivated"
            record_audit(
                company=request.user.company,
                actor=request.user,
                action=AuditLog.Action.USER_STATUS_CHANGED,
                entity_type="User",
                entity_id=user.id,
                summary=f"{state.capitalize()} user {user.email}",
                metadata={"before": old_active, "after": user.is_active},
            )
        return Response(UserSerializer(user).data)

    @action(detail=False, methods=["get", "post"], url_path="invites")
    def invites(self, request):
        if request.method == "GET":
            qs = Invite.objects.for_tenant(request.user.company).select_related("invited_by")
            return Response(InviteSerializer(qs, many=True).data)

        serializer = InviteCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        role = serializer.validated_data["role"]

        raw_token = Invite.generate_raw_token()
        with transaction.atomic():
            # Revoke any previous pending invites for the same email in this tenant
            Invite.objects.for_tenant(request.user.company).filter(
                email=email, accepted_at__isnull=True, revoked_at__isnull=True
            ).update(revoked_at=timezone.now())

            invite = Invite.objects.create(
                company=request.user.company,
                email=email,
                role=role,
                token_hash=Invite.hash_token(raw_token),
                expires_at=Invite.default_expiry(),
                invited_by=request.user,
            )
            record_audit(
                company=request.user.company,
                actor=request.user,
                action=AuditLog.Action.USER_INVITED,
                entity_type="Invite",
                entity_id=invite.id,
                summary=f"Invited {email} as {role}",
                metadata={"email": email, "role": role},
            )

        invite_url = f"{settings.FRONTEND_BASE_URL}/accept-invite?token={raw_token}"
        logger.info(
            "INVITE CREATED | company=%s | email=%s | role=%s | url=%s",
            request.user.company.name,
            email,
            role,
            invite_url,
        )

        data = InviteSerializer(invite).data
        data["invite_token"] = raw_token
        data["invite_url"] = invite_url
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["delete"], url_path=r"invites/(?P<invite_id>[^/.]+)")
    def revoke_invite(self, request, invite_id=None):
        invite = Invite.objects.for_tenant(request.user.company).filter(id=invite_id).first()
        if not invite:
            return Response(
                {"error": {"code": "not_found", "message": "Invite not found.", "details": {}}},
                status=status.HTTP_404_NOT_FOUND,
            )
        if invite.accepted_at is not None:
            return Response(
                {
                    "error": {
                        "code": "validation_error",
                        "message": "Accepted invites cannot be revoked.",
                        "details": {},
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        invite.revoked_at = timezone.now()
        invite.save(update_fields=["revoked_at", "updated_at"])
        record_audit(
            company=request.user.company,
            actor=request.user,
            action=AuditLog.Action.INVITE_REVOKED,
            entity_type="Invite",
            entity_id=invite.id,
            summary=f"Revoked invite for {invite.email}",
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AuditLogViewSet(TenantViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only tenant-scoped audit log accessible to Admins and Managers."""

    queryset = AuditLog.objects.select_related("actor").all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminOrManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["action", "entity_type", "actor"]
    search_fields = ["summary", "entity_id"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
