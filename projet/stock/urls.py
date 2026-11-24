from django.urls import path
from . import views

app_name = "stock"

urlpatterns = [
    path("", views.liste_lots, name="lots"),
    path("alertes/", views.alertes, name="alertes"),
    path("mouvements/", views.liste_mouvements, name="mouvements"),
    path("lots/<int:pk>/ajuster/", views.ajuster_lot, name="ajuster"),
    path("lots/<int:pk>/bloquer/", views.basculer_blocage_lot, name="bloquer"),
]