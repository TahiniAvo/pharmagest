from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import UtilisateurCreationForm
from .models import Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    add_form = UtilisateurCreationForm
    fieldsets = UserAdmin.fieldsets + (("Coordonnées", {"fields": ("telephone",)}),)
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": (
            "username", "first_name", "last_name", "email", "telephone", "groups", "password1", "password2")}),
    )
    list_display = ("username", "email", "first_name", "last_name", "is_active")

    def has_delete_permission(self, request, obj=None):
        return False                                                 