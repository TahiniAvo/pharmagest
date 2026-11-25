from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from coeur.exceptions import ErreurMetier
from fournisseurs.models import Fournisseur
from medicaments.models import Categorie, Medicament
from stock import services as services_stock
from stock.models import MouvementStock
from . import services
from .models import CommandeAchat, LigneAchat, ReceptionAchat


class AchatsTests(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_superuser("admin", "a@a.mg", "mdp12345")
        fournisseur = Fournisseur.objects.create(nom="Pharma SA", actif=True)
        categorie = Categorie.objects.create(nom="Antalgiques")
        self.medicament = Medicament.objects.create(
            nom_commercial="Paracétamol", categorie=categorie, forme="Comprimé",
            dosage="500 mg", prix_achat=Decimal("100"), prix_vente=Decimal("150"),
            seuil_alerte=10)
        self.commande = CommandeAchat.objects.create(
            fournisseur=fournisseur, cree_par=self.utilisateur, statut=services.BROUILLON)
        self.ligne = LigneAchat.objects.create(
            commande=self.commande, medicament=self.medicament,
            quantite_commandee=50, prix_achat_unitaire=Decimal("100"))

    def commander(self):
        services.valider_commande(self.commande, self.utilisateur)

    def saisie(self, quantite, numero_lot="L1", jours=365):
        return [{"ligne_achat": self.ligne, "quantite": quantite, "numero_lot": numero_lot,
                 "date_peremption": timezone.localdate() + timedelta(days=jours)}]

    def recevoir(self, quantite, **extra):
        return services.enregistrer_reception(
            self.commande, self.saisie(quantite, **extra), self.utilisateur)

    def test_commande_ne_modifie_pas_le_stock(self):
        self.commander()
        self.assertEqual(self.commande.statut, services.COMMANDEE)
        self.commande.refresh_from_db()
        self.assertEqual(self.commande.valide_par, self.utilisateur)
        self.assertIsNotNone(self.commande.date_commande)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 0)
        self.assertEqual(MouvementStock.objects.count(), 0)

    def test_reception_augmente_le_stock_et_trace(self):
        self.commander()
        reception = self.recevoir(20)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 20)
        self.commande.refresh_from_db()
        self.assertEqual(self.commande.statut, services.PARTIELLE)
        mouvement = MouvementStock.objects.get()
        self.assertEqual(mouvement.quantite, 20)
        self.assertEqual(mouvement.reference, reception.numero)
        self.assertEqual(reception.lignes.get().lot, mouvement.lot)

    def test_reception_complete(self):
        self.commander()
        self.recevoir(50)
        self.commande.refresh_from_db()
        self.assertEqual(self.commande.statut, services.RECUE)

    def test_receptions_partielles_successives(self):
        self.commander()
        self.recevoir(20)
        self.commande.refresh_from_db()
        self.recevoir(30, numero_lot="L2")
        self.commande.refresh_from_db()
        self.assertEqual(self.commande.statut, services.RECUE)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 50)

    def test_quantite_superieure_au_reste_annule_tout(self):
        self.commander()
        with self.assertRaises(ErreurMetier):
            self.recevoir(60)
        self.assertEqual(ReceptionAchat.objects.count(), 0)                                
        self.assertEqual(MouvementStock.objects.count(), 0)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 0)

    def test_lot_deja_perime_annule_tout(self):
        self.commander()
        with self.assertRaises(ErreurMetier):
            self.recevoir(10, jours=-1)
        self.assertEqual(ReceptionAchat.objects.count(), 0)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 0)

    def test_reception_sur_brouillon_refusee(self):
        with self.assertRaises(ErreurMetier):
            self.recevoir(10)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 0)

    def test_annulation_impossible_apres_reception(self):
        self.commander()
        self.recevoir(10)
        self.commande.refresh_from_db()
        with self.assertRaises(ErreurMetier):
            services.annuler_commande(self.commande, self.utilisateur)

    def test_validation_commande_vide_refusee(self):
        self.ligne.delete()
        with self.assertRaises(ErreurMetier):
            services.valider_commande(self.commande, self.utilisateur)

    def test_total_calcule(self):
        commande = services.commandes_avec_total().get(pk=self.commande.pk)
        self.assertEqual(commande.total_calcule, Decimal("5000.00"))

    def test_lien_reception_masque_sans_permission_de_lecture(self):
        reception = ReceptionAchat.objects.create(
            commande=self.commande, recu_par=self.utilisateur)
        utilisateur = get_user_model().objects.create_user("acheteur", password="mdp12345")
        permission = Permission.objects.get(
            content_type__app_label="achats", codename="view_commandeachat")
        utilisateur.user_permissions.add(permission)
        self.client.force_login(utilisateur)

        response = self.client.get(reverse("achats:detail", args=[self.commande.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response, reverse("achats:reception_detail", args=[reception.pk]))

    def test_double_envoi_du_formulaire_refuse(self):
        self.commander()
        self.client.force_login(self.utilisateur)
        adresse = reverse("achats:reception_creer", args=[self.commande.pk])
        self.client.get(adresse)                                          
        donnees = {
            "jeton": self.client.session[f"jeton_reception_{self.commande.pk}"],
            "note": "",
            "lignes-TOTAL_FORMS": "1", "lignes-INITIAL_FORMS": "1",
            "lignes-MIN_NUM_FORMS": "0", "lignes-MAX_NUM_FORMS": "1000",
            "lignes-0-ligne_achat_id": self.ligne.pk,
            "lignes-0-quantite": "10", "lignes-0-numero_lot": "L1",
            "lignes-0-date_peremption": str(timezone.localdate() + timedelta(days=365)),
        }
        self.client.post(adresse, donnees)
        self.client.post(adresse, donnees)                            
        self.assertEqual(ReceptionAchat.objects.count(), 1)
        self.assertEqual(services_stock.stock_disponible(self.medicament), 10)

    def test_detail_reception_affiche_la_quantite_recue(self):
        self.commander()
        reception = self.recevoir(12)
        self.client.force_login(self.utilisateur)
        reponse = self.client.get(
            reverse("achats:reception_detail", args=[reception.pk]))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "12")
        self.assertContains(reponse, reception.lignes.get().lot.numero_lot)