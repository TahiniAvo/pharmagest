from django.urls import path

from . import views

app_name = "coeur"

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("journal/", views.journal_audit, name="journal_audit"),
]