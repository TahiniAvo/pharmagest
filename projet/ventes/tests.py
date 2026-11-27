import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from clients.models import Client
from coeur.exceptions import ErreurMetier
from medicaments.models import Categorie, Medicament
from stock import services as services_stock
from stock.models import LotStock

from . import services
from .models import Paiement, RetourVente, Vente

PRIX = Decimal("1250.75")


def donner_permissions(utilisateur, *codes):
    for code in codes:
        utilisateur.user_permissions.add(
            Permission.objects.get(codename=code, content_type__app_label="ventes"))


def creer_lot(medicament, numero_lot, jours, quantite, utilisateur):
    services_stock.recevoir_lot(
        medicament, numero_lot, timezone.localdate() + timedelta(days=jours),
        quantite, utilisateur)
    return LotStock.objects.get(medicament=medicament, numero_lot=numero_lot)


class BaseTest(TestCase):

    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user(
            username="caissier", password="motdepasse123")
        categorie = Categorie.objects.create(nom="Antalgiques")
        self.medicament = Medicament.objects.create(
            nom_commercial="Paracétamol", dosage="500 mg", categorie=categorie,
            prix_achat=Decimal("500"), prix_vente=PRIX, seuil_alerte=5,
            actif=True)
        self.lot = creer_lot(self.medicament, "L1", 365, 20, self.utilisateur)

    def vendre(self, quantite=3, lot=None, mode="especes", montant=None,
               client=None, reference="", cle=None):
        total = (PRIX * quantite).quantize(Decimal("0.01"))
        return services.valider_vente(
            [(self.medicament, lot, quantite)], self.utilisateur,
            cle or uuid.uuid4(), client, mode,
            total if montant is None else montant, reference)

    def stock(self):
        self.lot.refresh_from_db()
        return self.lot.quantite_restante


class TestVente(BaseTest):
    def test_vente_deduit_le_stock_et_fige_le_prix(self):
        vente = self.vendre(3)
        self.assertEqual(self.stock(), 17)
        self.assertEqual(vente.total, Decimal("3752.25"))
        self.assertEqual(vente.montant_total, Decimal("3752.25"))
        self.assertEqual(vente.utilisateur, self.utilisateur)
                                                                       
        self.medicament.prix_vente = Decimal("9999")
        self.medicament.save()
        ligne = vente.lignes.get()
        self.assertEqual(ligne.prix_unitaire, PRIX)
        self.assertEqual(ligne.lot, self.lot)

    def test_quantite_superieure_au_stock_refusee(self):
        with self.assertRaises(ErreurMetier):
            self.vendre(21, montant=Decimal("1"))
        self.assertEqual(self.stock(), 20)
        self.assertEqual(Vente.objects.count(), 0)

    def test_quantite_nulle_ou_negative_refusee(self):
        for quantite in (0, -2):
            with self.assertRaises(ErreurMetier):
                services.valider_vente([(self.medicament, None, quantite)],
                                       self.utilisateur, uuid.uuid4(), None,
                                       "especes", Decimal("10"))
        self.assertEqual(self.stock(), 20)

    def test_lot_perime_refuse(self):
        LotStock.objects.filter(pk=self.lot.pk).update(
            date_peremption=timezone.localdate() - timedelta(days=1))
        with self.assertRaises(ErreurMetier):
            self.vendre(1)
        with self.assertRaises(ErreurMetier):
            self.vendre(1, lot=self.lot)
        self.assertEqual(Vente.objects.count(), 0)

    def test_lot_bloque_refuse(self):
        LotStock.objects.filter(pk=self.lot.pk).update(bloque=True)
        with self.assertRaises(ErreurMetier):
            self.vendre(1, lot=self.lot)
        self.assertEqual(self.stock(), 20)

    def test_medicament_archive_refuse(self):
        Medicament.objects.filter(pk=self.medicament.pk).update(actif=False)
        with self.assertRaises(ErreurMetier):
            self.vendre(1)

    def test_double_validation_refusee(self):
        cle = uuid.uuid4()
        self.vendre(3, cle=cle)
        with self.assertRaises(ErreurMetier):
            self.vendre(3, cle=cle)
        self.assertEqual(self.stock(), 17)                                       
        self.assertEqual(Vente.objects.count(), 1)

    def test_fefo_repartit_sur_deux_lots(self):
        lot_court = creer_lot(self.medicament, "L0", 30, 2, self.utilisateur)
        vente = self.vendre(5)
        lignes = {l.lot.numero_lot: l.quantite for l in vente.lignes.all()}
        self.assertEqual(lignes, {"L0": 2, "L1": 3})
        lot_court.refresh_from_db()
        self.assertEqual(lot_court.quantite_restante, 0)

    def test_lot_non_fefo_refuse_manuellement(self):
        lot_court = creer_lot(self.medicament, "L0", 30, 2, self.utilisateur)
        with self.assertRaises(ErreurMetier):
            self.vendre(1, lot=self.lot)
        self.assertEqual(self.stock(), 20)
        lot_court.refresh_from_db()
        self.assertEqual(lot_court.quantite_restante, 2)

    def test_lot_fefo_est_automatiquement_reparti(self):
        lot_court = creer_lot(self.medicament, "L0", 30, 2, self.utilisateur)
        vente = self.vendre(5, lot=lot_court)
        lignes = {l.lot.numero_lot: l.quantite for l in vente.lignes.all()}
        self.assertEqual(lignes, {"L0": 2, "L1": 3})

    def test_annulation_complete_si_une_ligne_echoue(self):
        articles = [(self.medicament, None, 3), (self.medicament, None, 100)]
        with self.assertRaises(ErreurMetier):
            services.valider_vente(articles, self.utilisateur, uuid.uuid4(),
                                   None, "especes", Decimal("100"))
        self.assertEqual(self.stock(), 20)                                     
        self.assertEqual(Vente.objects.count(), 0)


class TestPaiements(BaseTest):
    def test_paiement_partiel_exige_un_client(self):
        with self.assertRaises(ErreurMetier):
            self.vendre(2, montant=Decimal("100"))
        self.assertEqual(Vente.objects.count(), 0)
        client = Client.objects.create(nom="Jean")
        vente = self.vendre(2, montant=Decimal("100"), client=client)
        self.assertEqual(vente.statut_paiement[0], "Partiellement payée")
        self.assertEqual(vente.reste_a_payer, Decimal("2401.50"))

    def test_paiement_depassant_le_total_refuse(self):
        vente = self.vendre(1)
        with self.assertRaises(ErreurMetier):
            services.creer_paiement(vente, "especes", Decimal("1"), self.utilisateur)

    def test_paiement_electronique_reste_en_attente(self):
        vente = self.vendre(1, mode="mobile_money", reference="MM123")
        paiement = vente.paiements.get()
        self.assertEqual(paiement.statut, Paiement.EN_ATTENTE)
        self.assertEqual(vente.total_paye, 0)                                  
        self.assertEqual(vente.statut_paiement[0], "Paiement en attente")

    def test_paiement_electronique_sans_reference_refuse(self):
        with self.assertRaises(ErreurMetier):
            self.vendre(1, mode="mobile_money", reference="")
        self.assertEqual(Vente.objects.count(), 0)

    def test_reference_en_double_refusee(self):
        self.vendre(1, mode="mobile_money", reference="MM123")
        with self.assertRaises(ErreurMetier):
            self.vendre(1, mode="mobile_money", reference="MM123")

    def test_confirmation_apres_verification(self):
        vente = self.vendre(1, mode="mobile_money", reference="MM1")
        services.confirmer_paiement(vente.paiements.get(), self.utilisateur)
        self.assertEqual(vente.total_paye, PRIX)
        self.assertEqual(vente.statut_paiement[0], "Payée")
        with self.assertRaises(ErreurMetier):                                   
            services.confirmer_paiement(vente.paiements.get(), self.utilisateur)


class TestRetours(BaseTest):
    def test_retour_remet_en_stock_et_rembourse(self):
        vente = self.vendre(3)
        ligne = vente.lignes.get()
        retour = services.enregistrer_retour_vente(
            vente, self.utilisateur, [(ligne, 2, True)], "Erreur de produit",
            "especes")
        self.assertEqual(self.stock(), 19)
        self.assertEqual(retour.montant_total, Decimal("2501.50"))
        self.assertEqual(retour.montant_rembourse, Decimal("2501.50"))
        self.assertEqual(ligne.quantite_restante, 1)
        vente.refresh_from_db()
        self.assertEqual(vente.statut, Vente.PARTIELLEMENT_RETOURNEE)

    def test_retour_sans_remise_en_stock(self):
        vente = self.vendre(3)
        services.enregistrer_retour_vente(
            vente, self.utilisateur, [(vente.lignes.get(), 1, False)],
            "Boîte abîmée", "aucun")
        self.assertEqual(self.stock(), 17)

    def test_retour_superieur_a_la_quantite_vendue_refuse(self):
        vente = self.vendre(3)
        with self.assertRaises(ErreurMetier):
            services.enregistrer_retour_vente(
                vente, self.utilisateur, [(vente.lignes.get(), 4, True)], "Test")
        self.assertEqual(RetourVente.objects.count(), 0)
        self.assertEqual(self.stock(), 17)

    def test_lot_perime_non_remis_en_stock(self):
        vente = self.vendre(3)
        LotStock.objects.filter(pk=self.lot.pk).update(
            date_peremption=timezone.localdate() - timedelta(days=1))
        with self.assertRaises(ErreurMetier):
            services.enregistrer_retour_vente(
                vente, self.utilisateur, [(vente.lignes.get(), 1, True)], "Test")
        self.assertEqual(RetourVente.objects.count(), 0)                    
        self.assertEqual(self.stock(), 17)

    def test_remboursement_trop_eleve_refuse(self):
        vente = self.vendre(3)
        with self.assertRaises(ErreurMetier):
            services.enregistrer_retour_vente(
                vente, self.utilisateur, [(vente.lignes.get(), 1, True)],
                "Test", "especes", Decimal("5000"))

    def test_annulation_conserve_la_vente(self):
        vente = self.vendre(3)
        retour = services.annuler_vente(vente, self.utilisateur, "Erreur", "especes")
        vente.refresh_from_db()
        self.assertEqual(vente.statut, Vente.RETOURNEE)
        self.assertEqual(Vente.objects.count(), 1)                           
        self.assertEqual(retour.type_retour, RetourVente.TYPE_ANNULATION)
        self.assertEqual(retour.montant_rembourse, Decimal("3752.25"))
        self.assertEqual(self.stock(), 20)
        with self.assertRaises(ErreurMetier):                                          
            services.annuler_vente(vente, self.utilisateur, "Encore")


class TestVues(BaseTest):
    def test_acces_caisse_selon_permissions(self):
        url = reverse("ventes:caisse")
        self.assertEqual(self.client.get(url).status_code, 302)                 
        self.client.login(username="caissier", password="motdepasse123")
        self.assertEqual(self.client.get(url).status_code, 403)                    
        donner_permissions(self.utilisateur, "add_vente")
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_panier_refuse_quantite_trop_grande(self):
        donner_permissions(self.utilisateur, "add_vente")
        self.client.login(username="caissier", password="motdepasse123")
        url = reverse("ventes:ajouter_panier")
        self.client.post(url, {"medicament": self.medicament.pk, "quantite": 2})
        self.assertEqual(len(self.client.session["panier_caisse"]), 1)
        self.client.post(url, {"medicament": self.medicament.pk, "quantite": 500})
        self.assertEqual(self.client.session["panier_caisse"][0]["quantite"], 2)

    def test_confirmation_paiement_exige_la_permission(self):
        vente = self.vendre(1, mode="mobile_money", reference="MM9")
        paiement = vente.paiements.get()
        url = reverse("ventes:confirmer_paiement", args=[paiement.pk])
        self.client.login(username="caissier", password="motdepasse123")
        self.assertEqual(self.client.post(url).status_code, 403)
        paiement.refresh_from_db()
        self.assertEqual(paiement.statut, Paiement.EN_ATTENTE)
        donner_permissions(self.utilisateur, "change_paiement")
        self.client.post(url)
        paiement.refresh_from_db()
        self.assertEqual(paiement.statut, Paiement.CONFIRME)

    def test_historique_des_ventes_affiche_la_vente(self):
        vente = self.vendre(2)
        donner_permissions(self.utilisateur, "view_vente")
        self.client.login(username="caissier", password="motdepasse123")
        reponse = self.client.get(reverse("ventes:historique"))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, vente.numero)
        self.assertTemplateUsed(reponse, "ventes/historique.html")