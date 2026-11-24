from django.contrib import admin

from coeur.admin import AdminSansSuppression

from .models import LotStock, MouvementStock


@admin.register(LotStock)
class LotStockAdmin(AdminSansSuppression):

    list_display = ("medicament", "numero_lot", "date_peremption", "quantite_restante", "bloque")
    list_filter = ("bloque",)
    search_fields = ("medicament__nom_commercial", "numero_lot")
    readonly_fields = ("medicament", "numero_lot", "date_peremption", "quantite_recue", "quantite_restante")

    def has_add_permission(self, request):
        return False


@admin.register(MouvementStock)
class MouvementStockAdmin(AdminSansSuppression):
    list_display = ("date_mouvement", "lot", "type_mouvement", "quantite", "reference", "utilisateur")
    list_filter = ("type_mouvement",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False