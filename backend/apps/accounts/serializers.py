from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Company, Invite, User
from apps.core.models import AuditLog


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "slug",
            "allow_negative_stock",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "is_active", "created_at", "updated_at"]


class UserSerializer(serializers.ModelSerializer):
    company = CompanySerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "is_active",
            "company",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["full_name", "role", "is_active"]

    def validate(self, attrs):
        request = self.context.get("request")
        target: User = self.instance
        if request and target and request.user.pk == target.pk:
            if attrs.get("is_active") is False:
                raise serializers.ValidationError(
                    {"is_active": "You cannot deactivate your own account."}
                )
            if "role" in attrs and attrs["role"] != target.role:
                raise serializers.ValidationError({"role": "You cannot change your own role."})
        return attrs


class SignupSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=150)
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8)
    allow_negative_stock = serializers.BooleanField(required=False, default=False)

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        company = Company.objects.create(
            name=validated_data["company_name"].strip(),
            allow_negative_stock=validated_data.get("allow_negative_stock", False),
        )
        user = User.objects.create_user(
            company=company,
            email=validated_data["email"],
            full_name=validated_data["full_name"].strip(),
            password=validated_data["password"],
            role=User.Role.ADMIN,
        )
        refresh = RefreshToken.for_user(user)
        refresh["company_id"] = str(company.id)
        refresh["role"] = user.role
        refresh["email"] = user.email
        return {
            "user": user,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Add tenant metadata claims to JWT tokens and return user profile on login."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["company_id"] = str(user.company_id)
        token["role"] = user.role
        token["email"] = user.email
        return token

    def validate(self, attrs):
        if "email" in attrs and isinstance(attrs["email"], str):
            attrs["email"] = attrs["email"].strip().lower()
        data = super().validate(attrs)
        if not self.user.company.is_active:
            raise serializers.ValidationError("This company account is deactivated.")
        data["user"] = UserSerializer(self.user).data
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class InviteSerializer(serializers.ModelSerializer):
    invited_by_name = serializers.CharField(
        source="invited_by.full_name", read_only=True, default=None
    )
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Invite
        fields = [
            "id",
            "email",
            "role",
            "status",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "invited_by",
            "invited_by_name",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "invited_by",
            "invited_by_name",
            "created_at",
        ]


class InviteCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=User.Role.choices, default=User.Role.STAFF)

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized


class AcceptInviteSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source="actor.email", read_only=True, default=None)
    actor_name = serializers.CharField(source="actor.full_name", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "action",
            "entity_type",
            "entity_id",
            "summary",
            "metadata",
            "actor",
            "actor_email",
            "actor_name",
            "created_at",
        ]
        read_only_fields = fields
