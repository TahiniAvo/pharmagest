from django.contrib import admin

from coeur.admin import AdminSansSuppression

from .models import Client


@admin.register(Client)
class ClientAdmin(AdminSansSuppression):
    list_display = ("nom", "telephone", "actif")
    list_filter = ("actif",)
    search_fields = ("nom", "telephone")