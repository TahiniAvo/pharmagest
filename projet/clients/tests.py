from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .forms import ClientForm
from .models import Client


class ClientTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_superuser("admin", "a@a.mg", "mdp12345")
        self.client.force_login(admin)

    def test_creation_client(self):
        reponse = self.client.post(reverse("clients:creer"), {
            "nom": "Rakoto", "telephone": "034 00 000 00", "adresse": "", "actif": "on"})
        self.assertEqual(reponse.status_code, 302)
        self.assertEqual(Client.objects.count(), 1)

    def test_telephone_invalide(self):
        self.assertFalse(ClientForm(data={"nom": "X", "telephone": "abc"}).is_valid())

    def test_desactivation(self):
        personne = Client.objects.create(nom="Rakoto", actif=True)
        self.client.post(reverse("clients:basculer", args=[personne.pk]))
        personne.refresh_from_db()
        self.assertFalse(personne.actif)

    def test_liste_des_clients_affiche_le_template_reel(self):
        Client.objects.create(nom="Rakoto", telephone="034 00 000 00")
        reponse = self.client.get(reverse("clients:liste"))
        self.assertEqual(reponse.status_code, 200)
        self.assertTemplateUsed(reponse, "clients/liste.html")
        self.assertContains(reponse, "Rakoto")
        self.assertContains(reponse, "Ajouter un client")