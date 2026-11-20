from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .forms import FournisseurForm
from .models import Fournisseur


class FournisseurTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@a.mg", "mdp12345")
        self.client.force_login(self.admin)

    def test_telephone_invalide(self):
        formulaire = FournisseurForm(data={"nom": "Pharma SA", "telephone": "abc", "actif": True})
        self.assertFalse(formulaire.is_valid())

    def test_desactivation(self):
        fournisseur = Fournisseur.objects.create(nom="Pharma SA", actif=True)
        self.client.post(reverse("fournisseurs:basculer", args=[fournisseur.pk]))
        fournisseur.refresh_from_db()
        self.assertFalse(fournisseur.actif)

    def test_recherche_par_nom(self):
        Fournisseur.objects.create(nom="Alpha Pharma", actif=True)
        Fournisseur.objects.create(nom="Beta Labo", actif=True)
        reponse = self.client.get(reverse("fournisseurs:liste"), {"q": "alpha"})
        self.assertContains(reponse, "Alpha Pharma")
        self.assertNotContains(reponse, "Beta Labo")