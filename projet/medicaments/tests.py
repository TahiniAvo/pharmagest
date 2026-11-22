from datetime import timedelta
import base64
from decimal import Decimal
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test import override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from stock.models import LotStock
from .forms import MedicamentForm
from .models import Categorie, Medicament
from . import services


class MedicamentTests(TestCase):
    def setUp(self):
        self.utilisateur_modele = get_user_model()
        self.admin = self.utilisateur_modele.objects.create_superuser(
            "admin", "admin@exemple.mg", "mdp12345")
        self.categorie = Categorie.objects.create(nom="Antalgiques")

    def creer(self, nom="Paracétamol", **extra):
        return Medicament.objects.create(
            nom_commercial=nom, categorie=self.categorie, forme="Comprimé", dosage="500 mg",
            prix_achat=Decimal("100"), prix_vente=Decimal("150"), seuil_alerte=10, **extra)

    def donnees(self, **extra):
        donnees = {"nom_commercial": "Doliprane", "categorie": self.categorie.pk,
                   "forme": "comprime", "dosage": "1 g", "laboratoire": "Sanofi",
                   "prix_achat": "100", "prix_vente": "150", "seuil_alerte": "10"}
        donnees.update(extra)
        return donnees

    def test_formulaire_valide(self):
        self.assertTrue(MedicamentForm(data=self.donnees()).is_valid())

    def test_photo_png_valide_persiste(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
            "YAAAAAYAAjCB0C8AAAAASUVORK5CYII="
        )
        photo = SimpleUploadedFile("medicament.png", png, content_type="image/png")
        formulaire = MedicamentForm(data=self.donnees(), files={"photo": photo})
        self.assertTrue(formulaire.is_valid(), formulaire.errors)
        medicament = formulaire.save()
        medicament.refresh_from_db()
        self.assertTrue(medicament.photo.name.startswith("medicaments/"))

    def test_photo_non_image_refusee(self):
        photo = SimpleUploadedFile(
            "medicament.txt", b"texte non image", content_type="text/plain")
        formulaire = MedicamentForm(data=self.donnees(), files={"photo": photo})
        self.assertFalse(formulaire.is_valid())
        self.assertIn("photo", formulaire.errors)

    def test_creation_et_modification_crud_par_http(self):
        self.client.force_login(self.admin)
        reponse = self.client.post(reverse("medicaments:creer"), self.donnees())
        self.assertEqual(reponse.status_code, 302)
        medicament = Medicament.objects.get(nom_commercial="Doliprane")
        reponse = self.client.post(
            reverse("medicaments:modifier", args=[medicament.pk]),
            self.donnees(nom_commercial="Doliprane 1000", prix_vente="180"),
        )
        self.assertEqual(reponse.status_code, 302)
        medicament.refresh_from_db()
        self.assertEqual(medicament.nom_commercial, "Doliprane 1000")
        self.assertEqual(medicament.prix_vente, Decimal("180"))

    def test_photo_valide_persiste_via_http(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
            "YAAAAAYAAjCB0C8AAAAASUVORK5CYII="
        )
        photo = SimpleUploadedFile("photo-http.png", png, content_type="image/png")
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.admin)
                reponse = self.client.post(
                    reverse("medicaments:creer"),
                    {**self.donnees(nom_commercial="Médicament photo"), "photo": photo},
                )
                self.assertEqual(reponse.status_code, 302)
                medicament = Medicament.objects.get(nom_commercial="Médicament photo")
                medicament.refresh_from_db()
                self.assertTrue(medicament.photo.name.startswith("medicaments/"))
                self.assertTrue(medicament.photo.storage.exists(medicament.photo.name))

    def test_prix_negatif_refuse(self):
        self.assertFalse(MedicamentForm(data=self.donnees(prix_vente="-5")).is_valid())

    def test_code_barres_unique(self):
        self.creer(code_barres="12345")
        formulaire = MedicamentForm(data=self.donnees(code_barres="12345"))
        self.assertFalse(formulaire.is_valid())

    def test_suppression_sans_historique(self):
        medicament = self.creer()
        self.assertEqual(services.supprimer_ou_archiver(medicament), "supprime")
        self.assertEqual(Medicament.objects.count(), 0)

    def test_archivage_avec_historique(self):
        medicament = self.creer()
        LotStock.objects.create(
            medicament=medicament, numero_lot="L1", quantite_recue=5, quantite_restante=5,
            date_peremption=timezone.localdate() + timedelta(days=100))
        self.assertEqual(services.supprimer_ou_archiver(medicament), "archive")
        medicament.refresh_from_db()
        self.assertFalse(medicament.actif)

    def test_categorie_utilisee_non_supprimable(self):
        self.creer()
        self.client.force_login(self.admin)
        self.client.post(reverse("medicaments:categorie_supprimer", args=[self.categorie.pk]))
        self.assertTrue(Categorie.objects.filter(pk=self.categorie.pk).exists())

    def test_liste_et_recherche(self):
        self.creer("Aspirine")
        self.creer("Vitamine C")
        self.client.force_login(self.admin)
        reponse = self.client.get(reverse("medicaments:liste"), {"q": "aspi"})
        self.assertContains(reponse, "Aspirine")
        self.assertNotContains(reponse, "Vitamine C")

    def test_acces_sans_permission_interdit(self):
        simple = self.utilisateur_modele.objects.create_user("simple", password="mdp12345")
        self.client.force_login(simple)
        reponse = self.client.get(reverse("medicaments:liste"))
        self.assertEqual(reponse.status_code, 403)