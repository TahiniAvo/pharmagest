from django.urls import path

from . import views

app_name = "ventes"

urlpatterns = [
            
    path("", views.caisse, name="caisse"),
    path("panier/ajouter/", views.ajouter_panier, name="ajouter_panier"),
    path("panier/code-barres/", views.ajouter_code_barres, name="ajouter_code_barres"),
    path("panier/<int:index>/modifier/", views.modifier_panier, name="modifier_panier"),
    path("panier/<int:index>/retirer/", views.retirer_panier, name="retirer_panier"),
    path("panier/vider/", views.vider_panier, name="vider_panier"),
    path("valider/", views.validation_vente, name="validation"),
                
    path("historique/", views.historique, name="historique"),
    path("<int:pk>/", views.detail_vente, name="detail"),
    path("<int:pk>/recu/", views.recu_vente, name="recu"),
               
    path("<int:pk>/paiement/", views.ajouter_paiement, name="ajouter_paiement"),
    path("paiements/<int:pk>/confirmer/", views.confirmer_paiement, name="confirmer_paiement"),
    path("paiements/<int:pk>/refuser/", views.refuser_paiement, name="refuser_paiement"),
                            
    path("<int:pk>/retour/", views.retour_vente, name="retour"),
    path("<int:pk>/annuler/", views.annuler_vente, name="annulation"),
    path("retours/", views.liste_retours, name="liste_retours"),
    path("retours/<int:pk>/", views.detail_retour, name="detail_retour"),
]