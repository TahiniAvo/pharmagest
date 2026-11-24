from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from coeur.exceptions import ErreurMetier
from medicaments.models import Categorie, Medicament
from . import services
from .models import LotStock, MouvementStock


class ServicesStockTests(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user("caisse", password="mdp12345")
        categorie = Categorie.objects.create(nom="Antalgiques")
        self.medicament = Medicament.objects.create(
            nom_commercial="Paracétamol", categorie=categorie, forme="Comprimé",
            dosage="500 mg", prix_achat=Decimal("100"), prix_vente=Decimal("150"),
            seuil_alerte=10)

    def entree(self, numero, jours, quantite):
        return services.recevoir_lot(
            self.medicament, numero, timezone.localdate() + timedelta(days=jours),
            quantite, self.utilisateur)

    def test_reception_cree_lot_et_mouvement(self):
        lot = self.entree("L1", 200, 20)
        self.assertEqual(services.stock_disponible(self.medicament), 20)
        self.assertEqual(lot.quantite_recue, 20)
        self.assertEqual(MouvementStock.objects.count(), 1)

    def test_meme_lot_complete_le_lot_existant(self):
        self.entree("L1", 200, 20)
        lot = self.entree("L1", 200, 5)
        self.assertEqual(LotStock.objects.count(), 1)
        self.assertEqual(lot.quantite_restante, 25)
        self.assertEqual(MouvementStock.objects.count(), 2)

    def test_reception_lot_perime_refusee(self):
        with self.assertRaises(ErreurMetier):
            self.entree("VIEUX", -1, 5)
        self.assertEqual(MouvementStock.objects.count(), 0)

    def test_sortie_trop_grande_refusee(self):
        lot = self.entree("L1", 200, 5)
        with self.assertRaises(ErreurMetier):
            services.enregistrer_sortie(lot, 6, self.utilisateur)
        lot.refresh_from_db()
        self.assertEqual(lot.quantite_restante, 5)

    def test_sortie_normale_tracee(self):
        lot = self.entree("L1", 200, 5)
        services.enregistrer_sortie(lot, 3, self.utilisateur, reference="Vente V1")
        lot.refresh_from_db()
        self.assertEqual(lot.quantite_restante, 2)
        mouvement = MouvementStock.objects.get(type_mouvement=services.TYPE_SORTIE_VENTE)
        self.assertEqual(mouvement.quantite, -3)

    def test_lot_perime_non_vendable(self):
        lot = LotStock.objects.create(
            medicament=self.medicament, numero_lot="P1", quantite_recue=10,
            quantite_restante=10,
            date_peremption=timezone.localdate() - timedelta(days=1))
        with self.assertRaises(ErreurMetier):
            services.enregistrer_sortie(lot, 1, self.utilisateur)
        self.assertEqual(services.stock_disponible(self.medicament), 0)

    def test_lot_bloque_non_vendable(self):
        lot = self.entree("B1", 200, 10)
        lot.bloque = True
        lot.save(update_fields=["bloque"])
        with self.assertRaises(ErreurMetier):
            services.enregistrer_sortie(lot, 1, self.utilisateur)

    def test_fefo_prend_le_lot_le_plus_proche(self):
        self.entree("LONG", 300, 10)
        proche = self.entree("COURT", 30, 10)
        repartition = services.allouer_fefo(self.medicament, 15)
        self.assertEqual(repartition[0], (proche, 10))
        self.assertEqual(repartition[1][1], 5)

    def test_correction_tracee(self):
        lot = self.entree("L1", 200, 10)
        services.corriger_stock(lot, 7, self.utilisateur, "Casse")
        lot.refresh_from_db()
        self.assertEqual(lot.quantite_restante, 7)
        mouvement = MouvementStock.objects.filter(
            type_mouvement=services.TYPE_CORRECTION).get()
        self.assertEqual(mouvement.quantite, -3)

    def test_correction_sans_motif_refusee(self):
        lot = self.entree("L1", 200, 10)
        with self.assertRaises(ErreurMetier):
            services.corriger_stock(lot, 5, self.utilisateur, "  ")