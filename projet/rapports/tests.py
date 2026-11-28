from decimal import Decimal
from datetime import timedelta
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from rapports import pdf
from rapports.formulaires import FiltrePeriodeForm
from medicaments.models import Categorie, Medicament
from stock import services as stock_services
from ventes import services as vente_services
from ventes.models import Vente
from fournisseurs.models import Fournisseur
from achats import services as achat_services
from achats.models import CommandeAchat, LigneAchat


class OutilsPdfTest(SimpleTestCase):
    def test_montant_deux_decimales(self):
        self.assertEqual(pdf.montant(Decimal("12.5")), "12.50")

    def test_montant_vide(self):
        self.assertEqual(pdf.montant(None), "0.00")

    def test_recu_pdf_valide(self):
        donnees = {
            "numero": "V-0001", "date": "18/11/2026", "utilisateur": "caissier", "client": None,
            "lignes": [{"medicament": "Paracétamol <500> & co", "lot": "L1", "quantite": 3,
                        "prix_unitaire": Decimal("1.50"), "sous_total": Decimal("4.50")}],
            "total": Decimal("4.50"),
            "paiements": [{"mode": "Espèces", "montant": Decimal("4.50"), "statut": "Confirmé"}],
        }
        reponse = pdf.pdf_recu(donnees)
        self.assertEqual(reponse["Content-Type"], "application/pdf")
        self.assertTrue(reponse.content.startswith(b"%PDF"))                                           


class FiltrePeriodeTest(SimpleTestCase):
    def test_debut_apres_fin_refuse(self):
        formulaire = FiltrePeriodeForm({"debut": "2026-11-30", "fin": "2026-11-01"})
        self.assertFalse(formulaire.is_valid())

    def test_periode_valide(self):
        formulaire = FiltrePeriodeForm({"debut": "2026-11-01", "fin": "2026-11-30"})
        self.assertTrue(formulaire.is_valid())


class PermissionsRapportsTest(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user("testeur", password="MotDePasse123!")

    def donner(self, application, code):
        permission = Permission.objects.get(content_type__app_label=application, codename=code)
        self.utilisateur.user_permissions.add(permission)

    def test_tableau_de_bord_exige_connexion(self):
        reponse = self.client.get(reverse("rapports:tableau_de_bord"))
        self.assertEqual(reponse.status_code, 302)

    def test_tableau_de_bord_sans_permission_affiche_message(self):
        self.client.login(username="testeur", password="MotDePasse123!")
        reponse = self.client.get(reverse("rapports:tableau_de_bord"))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "Aucun indicateur")

    def test_pdf_sans_permission_interdit(self):
        self.client.login(username="testeur", password="MotDePasse123!")
        reponse = self.client.get(reverse("rapports:recu_pdf", args=[1]))
        self.assertEqual(reponse.status_code, 403)

    def test_rapport_ventes_avec_permission(self):
        self.donner("ventes", "view_vente")
        self.client.login(username="testeur", password="MotDePasse123!")
        reponse = self.client.get(reverse("rapports:rapport_ventes_pdf"))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "application/pdf")

    def test_rapport_ventes_periode_invalide_redirige(self):
        self.donner("ventes", "view_vente")
        self.client.login(username="testeur", password="MotDePasse123!")
        reponse = self.client.get(reverse("rapports:rapport_ventes_pdf"),
                                  {"debut": "2026-11-30", "fin": "2026-11-01"})
        self.assertRedirects(reponse, reverse("rapports:index"))

    def test_rapport_peremption_delai_invalide(self):
        self.donner("stock", "view_lotstock")
        self.client.login(username="testeur", password="MotDePasse123!")
        reponse = self.client.get(reverse("rapports:rapport_peremption_pdf"), {"jours": "-5"})
        self.assertRedirects(reponse, reverse("rapports:index"))


class TableauDeBordValeursTest(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_superuser(
            "gestionnaire", "gestionnaire@exemple.mg", "mdp12345")
        categorie = Categorie.objects.create(nom="Antalgiques")
        self.medicament = Medicament.objects.create(
            nom_commercial="Paracétamol",
            categorie=categorie,
            forme="comprime",
            dosage="500 mg",
            prix_achat=Decimal("100"),
            prix_vente=Decimal("150"),
            seuil_alerte=10,
            actif=True,
        )
        stock_services.recevoir_lot(
            self.medicament,
            "LOT-DASH",
            timezone.localdate() + timedelta(days=365),
            5,
            self.utilisateur,
        )
        vente_services.valider_vente(
            [(self.medicament, None, 1)],
            self.utilisateur,
            uuid.uuid4(),
            mode="especes",
            montant=Decimal("150"),
        )

    def test_indicateurs_affichent_les_valeurs_reelles(self):
        self.client.force_login(self.utilisateur)
        reponse = self.client.get(reverse("rapports:tableau_de_bord"))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "Médicaments actifs")
        self.assertContains(reponse, "Ventes du jour")
        self.assertContains(reponse, "150,00 Ar")
        self.assertContains(reponse, "Stocks faibles")
        contexte = reponse.context
        self.assertEqual(contexte["nombre_medicaments"], 1)
        self.assertEqual(contexte["ventes_du_jour"], 1)
        self.assertEqual(contexte["montant_jour"], Decimal("150"))


class DocumentsAchatsTest(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_superuser(
            "administrateur", "admin@exemple.mg", "mdp12345")
        fournisseur = Fournisseur.objects.create(
            nom="Fournisseur Test",
            adresse="Antananarivo",
            telephone="+261 20 00 000",
        )
        categorie = Categorie.objects.create(nom="Vitamines")
        medicament = Medicament.objects.create(
            nom_commercial="Vitamine C",
            categorie=categorie,
            forme="comprime",
            dosage="1 g",
            prix_achat=Decimal("200"),
            prix_vente=Decimal("300"),
            seuil_alerte=5,
        )
        self.commande = CommandeAchat.objects.create(
            fournisseur=fournisseur,
            cree_par=self.utilisateur,
            statut=achat_services.BROUILLON,
        )
        self.ligne = LigneAchat.objects.create(
            commande=self.commande,
            medicament=medicament,
            quantite_commandee=10,
            prix_achat_unitaire=Decimal("200"),
        )

    def test_bon_commande_pdf_http(self):
        achat_services.valider_commande(self.commande, self.utilisateur)
        self.client.force_login(self.utilisateur)
        reponse = self.client.get(
            reverse("rapports:bon_commande_pdf", args=[self.commande.pk]))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "application/pdf")
        self.assertTrue(reponse.content.startswith(b"%PDF"))

    def test_bon_reception_pdf_http(self):
        achat_services.valider_commande(self.commande, self.utilisateur)
        reception = achat_services.enregistrer_reception(
            self.commande,
            [{
                "ligne_achat": self.ligne,
                "quantite": 10,
                "numero_lot": "LOT-C",
                "date_peremption": timezone.localdate() + timedelta(days=300),
            }],
            self.utilisateur,
        )
        self.client.force_login(self.utilisateur)
        reponse = self.client.get(
            reverse("rapports:bon_reception_pdf", args=[reception.pk]))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "application/pdf")
        self.assertTrue(reponse.content.startswith(b"%PDF"))