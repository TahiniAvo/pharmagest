from django.contrib import admin

from coeur.admin import AdminSansSuppression

from .models import Categorie, Medicament


@admin.register(Categorie)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ("nom", "description")
    search_fields = ("nom",)


@admin.register(Medicament)
class MedicamentAdmin(AdminSansSuppression):
    list_display = ("nom_commercial", "dosage", "categorie", "prix_vente", "seuil_alerte", "actif")
    list_filter = ("categorie", "actif", "forme")
    search_fields = ("nom_commercial", "code_barres")