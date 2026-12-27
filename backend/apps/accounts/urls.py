from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    AcceptInviteView,
    AuditLogViewSet,
    InviteValidateView,
    LoginView,
    LogoutView,
    MeView,
    RefreshView,
    SignupView,
    TenantSettingsView,
    UserViewSet,
)

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")

urlpatterns = [
    path("auth/signup/", SignupView.as_view(), name="auth-signup"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/invites/validate/", InviteValidateView.as_view(), name="invite-validate"),
    path("auth/invites/accept/", AcceptInviteView.as_view(), name="invite-accept"),
    path("tenant/settings/", TenantSettingsView.as_view(), name="tenant-settings"),
    path("", include(router.urls)),
]
