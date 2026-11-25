from django.urls import path
from . import views

app_name = "achats"

urlpatterns = [
    path("", views.liste_commandes, name="liste"),
    path("nouvelle/", views.creer_commande, name="creer"),
    path("<int:pk>/", views.detail_commande, name="detail"),
    path("<int:pk>/modifier/", views.modifier_commande, name="modifier"),
    path("<int:pk>/confirmer/", views.confirmer_commande, name="confirmer"),
    path("<int:pk>/annuler/", views.annuler_commande, name="annuler"),
    path("<int:pk>/supprimer/", views.supprimer_commande, name="supprimer"),
    path("<int:pk>/reception/", views.creer_reception, name="reception_creer"),
    path("receptions/", views.liste_receptions, name="receptions"),
    path("receptions/<int:pk>/", views.detail_reception, name="reception_detail"),
]