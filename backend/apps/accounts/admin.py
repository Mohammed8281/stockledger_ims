from django.contrib import admin

from apps.accounts.models import Company, Invite, User
from apps.core.models import AuditLog

admin.site.register(Company)
admin.site.register(User)
admin.site.register(Invite)
admin.site.register(AuditLog)
