from django.urls import path

from . import views

app_name = "rapports"

urlpatterns = [
    path("", views.index, name="index"),
    path("tableau-de-bord/", views.tableau_de_bord, name="tableau_de_bord"),
    path("ventes/", views.rapport_ventes_pdf, name="rapport_ventes_pdf"),
    path("achats/", views.rapport_achats_pdf, name="rapport_achats_pdf"),
    path("stock/", views.rapport_stock_pdf, name="rapport_stock_pdf"),
    path("peremptions/", views.rapport_peremption_pdf, name="rapport_peremption_pdf"),
    path("ventes/<int:pk>/recu/", views.recu_pdf, name="recu_pdf"),
    path("ventes/<int:pk>/facture/", views.facture_pdf, name="facture_pdf"),
    path("retours/<int:pk>/", views.retour_pdf, name="retour_pdf"),
    path("achats/<int:pk>/bon/", views.bon_commande_pdf, name="bon_commande_pdf"),
    path("receptions/<int:pk>/bon/", views.bon_reception_pdf, name="bon_reception_pdf"),
]