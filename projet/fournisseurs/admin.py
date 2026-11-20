from django.contrib import admin

from coeur.admin import AdminSansSuppression

from .models import Fournisseur


@admin.register(Fournisseur)
class FournisseurAdmin(AdminSansSuppression):
    list_display = ("nom", "telephone", "email", "actif")
    list_filter = ("actif",)
    search_fields = ("nom", "telephone")