from django.contrib import admin

from .models import JournalAudit


class AdminSansSuppression(admin.ModelAdmin):

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(JournalAudit)
class JournalAuditAdmin(AdminSansSuppression):
    list_display = ("date_action", "utilisateur", "action", "modele", "objet_id")
    list_filter = ("action",)
    search_fields = ("description", "utilisateur__username")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False