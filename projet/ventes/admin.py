from django.contrib import admin

from .models import LigneRetour, LigneVente, Paiement, RetourVente, Vente


class LectureSeule(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Vente)
class VenteAdmin(LectureSeule):
    list_display = ("numero", "date_vente", "utilisateur", "total", "statut")
    search_fields = ("numero",)


@admin.register(Paiement)
class PaiementAdmin(LectureSeule):
    list_display = ("vente", "mode", "montant", "statut")


@admin.register(RetourVente)
class RetourVenteAdmin(LectureSeule):
    list_display = ("numero", "vente", "type_retour", "montant_rembourse")


admin.site.register(LigneVente, LectureSeule)
admin.site.register(LigneRetour, LectureSeule)