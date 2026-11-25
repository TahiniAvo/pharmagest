from django.contrib import admin

from coeur.admin import AdminSansSuppression

from .models import CommandeAchat, LigneAchat, LigneReception, ReceptionAchat


class LigneAchatInline(admin.TabularInline):
    model = LigneAchat
    extra = 0


@admin.register(CommandeAchat)
class CommandeAchatAdmin(AdminSansSuppression):
    list_display = ("numero", "fournisseur", "statut", "date_creation")
    list_filter = ("statut",)
    inlines = [LigneAchatInline]


admin.site.register(ReceptionAchat, AdminSansSuppression)
admin.site.register(LigneReception, AdminSansSuppression)