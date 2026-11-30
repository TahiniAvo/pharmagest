# 10. Tests automatisés

Les tests sont écrits avec Django `TestCase` dans les dossiers des applications :

- achats/tests.py ;
- stock/tests.py ;
- ventes/tests.py ;
- medicaments/tests.py ;
- clients/tests.py ;
- utilisateurs/tests.py ;
- rapports/tests.py.

Ils testent les achats, les réceptions, le stock, les ventes, les retours, les permissions, les photos, les PDF et le tableau de bord.

Pour lancer les tests :

```powershell
python manage.py test
```

La suite contient 98 tests qui passent au total.

## Fichier `achats/tests.py`

```python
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
```

## Fichier `stock/tests.py`

```python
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
```

## Fichier `ventes/tests.py`

```python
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
```

## Fichier `medicaments/tests.py`

```python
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
```

## Fichier `clients/tests.py`

```python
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
```

## Fichier `utilisateurs/tests.py`

```python
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import CommandError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from utilisateurs import roles

Utilisateur = get_user_model()


class RolesEtPermissionsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("creer_roles", verbosity=0)

    def creer(self, nom, role):
        utilisateur = Utilisateur.objects.create_user(nom, f"{nom}@exemple.mg", "motdepasse123")
        utilisateur.groups.add(Group.objects.get(name=role))
        return utilisateur

    def test_cinq_roles_crees(self):
        self.assertEqual(Group.objects.count(), 5)

    def test_visiteur_anonyme_redirige_vers_connexion(self):
        reponse = self.client.get(reverse("utilisateurs:liste"))
        self.assertRedirects(reponse, f"{reverse('utilisateurs:connexion')}?next={reverse('utilisateurs:liste')}")

    def test_connexion_utilise_le_gabarit_dedie_et_le_bon_lien_oubli(self):
        reponse = self.client.get(reverse("utilisateurs:connexion"))
        self.assertTemplateUsed(reponse, "registration/login.html")
        self.assertTemplateUsed(reponse, "base_connexion.html")
        self.assertContains(reponse, reverse("utilisateurs:reinitialisation"))
        self.assertNotContains(reponse, "menuLateral")

    def test_caissier_acces_interdit_a_la_liste_des_utilisateurs(self):
        self.client.force_login(self.creer("caissier1", roles.CAISSIER))
        self.assertEqual(self.client.get(reverse("utilisateurs:liste")).status_code, 403)

    def test_administrateur_acces_autorise(self):
        self.client.force_login(self.creer("admin1", roles.ADMINISTRATEUR))
        self.assertEqual(self.client.get(reverse("utilisateurs:liste")).status_code, 200)

    def test_permissions_du_caissier(self):
        caissier = self.creer("caissier2", roles.CAISSIER)
        self.assertTrue(caissier.has_perm("ventes.add_vente"))
        self.assertFalse(caissier.has_perm("achats.valider_commande"))
        self.assertFalse(caissier.has_perm("medicaments.delete_medicament"))

    def test_mot_de_passe_jamais_en_clair(self):
        utilisateur = self.creer("hache1", roles.CAISSIER)
        self.assertNotEqual(utilisateur.password, "motdepasse123")
        self.assertTrue(utilisateur.check_password("motdepasse123"))

    def test_compte_desactive_ne_peut_pas_se_connecter(self):
        utilisateur = self.creer("inactif1", roles.CAISSIER)
        utilisateur.is_active = False
        utilisateur.save()
        self.assertFalse(self.client.login(username="inactif1", password="motdepasse123"))


class ComptesDeDemonstrationTest(TestCase):
    @override_settings(DEBUG=True)
    def test_cree_un_compte_connectable_par_role_et_peut_etre_relance(self):
        call_command("creer_comptes_test", verbosity=0)
        call_command("creer_comptes_test", verbosity=0)

        comptes_attendus = {
            "demo_administrateur": ("Demo-Admin-2026!", roles.ADMINISTRATEUR),
            "demo_pharmacien": ("Demo-Pharmacien-2026!", roles.PHARMACIEN),
            "demo_stock": ("Demo-Stock-2026!", roles.GESTIONNAIRE_STOCK),
            "demo_caissier": ("Demo-Caissier-2026!", roles.CAISSIER),
            "demo_gestion": ("Demo-Gestion-2026!", roles.RESPONSABLE_GESTION),
        }
        self.assertEqual(Utilisateur.objects.filter(username__in=comptes_attendus).count(), 5)
        for identifiant, (mot_de_passe, role) in comptes_attendus.items():
            compte = Utilisateur.objects.get(username=identifiant)
            self.assertTrue(compte.check_password(mot_de_passe))
            self.assertEqual(compte.roles, [role])
            self.assertFalse(compte.is_staff)
            self.assertFalse(compte.is_superuser)
            self.assertTrue(self.client.login(username=identifiant, password=mot_de_passe))
            self.client.logout()

    @override_settings(DEBUG=False)
    def test_refuse_la_creation_hors_mode_debug(self):
        with self.assertRaises(CommandError):
            call_command("creer_comptes_test")
        self.assertFalse(Utilisateur.objects.filter(username__startswith="demo_").exists())
```

## Fichier `rapports/tests.py`

```python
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
```

## Fichier `achats/tests.py`

```python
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
```

## Fichier `stock/tests.py`

```python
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
```

## Fichier `ventes/tests.py`

```python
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
```

## Fichier `medicaments/tests.py`

```python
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
```

## Fichier `clients/tests.py`

```python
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
```

## Fichier `utilisateurs/tests.py`

```python
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import CommandError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from utilisateurs import roles

Utilisateur = get_user_model()


class RolesEtPermissionsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("creer_roles", verbosity=0)

    def creer(self, nom, role):
        utilisateur = Utilisateur.objects.create_user(nom, f"{nom}@exemple.mg", "motdepasse123")
        utilisateur.groups.add(Group.objects.get(name=role))
        return utilisateur

    def test_cinq_roles_crees(self):
        self.assertEqual(Group.objects.count(), 5)

    def test_visiteur_anonyme_redirige_vers_connexion(self):
        reponse = self.client.get(reverse("utilisateurs:liste"))
        self.assertRedirects(reponse, f"{reverse('utilisateurs:connexion')}?next={reverse('utilisateurs:liste')}")

    def test_connexion_utilise_le_gabarit_dedie_et_le_bon_lien_oubli(self):
        reponse = self.client.get(reverse("utilisateurs:connexion"))
        self.assertTemplateUsed(reponse, "registration/login.html")
        self.assertTemplateUsed(reponse, "base_connexion.html")
        self.assertContains(reponse, reverse("utilisateurs:reinitialisation"))
        self.assertNotContains(reponse, "menuLateral")

    def test_caissier_acces_interdit_a_la_liste_des_utilisateurs(self):
        self.client.force_login(self.creer("caissier1", roles.CAISSIER))
        self.assertEqual(self.client.get(reverse("utilisateurs:liste")).status_code, 403)

    def test_administrateur_acces_autorise(self):
        self.client.force_login(self.creer("admin1", roles.ADMINISTRATEUR))
        self.assertEqual(self.client.get(reverse("utilisateurs:liste")).status_code, 200)

    def test_permissions_du_caissier(self):
        caissier = self.creer("caissier2", roles.CAISSIER)
        self.assertTrue(caissier.has_perm("ventes.add_vente"))
        self.assertFalse(caissier.has_perm("achats.valider_commande"))
        self.assertFalse(caissier.has_perm("medicaments.delete_medicament"))

    def test_mot_de_passe_jamais_en_clair(self):
        utilisateur = self.creer("hache1", roles.CAISSIER)
        self.assertNotEqual(utilisateur.password, "motdepasse123")
        self.assertTrue(utilisateur.check_password("motdepasse123"))

    def test_compte_desactive_ne_peut_pas_se_connecter(self):
        utilisateur = self.creer("inactif1", roles.CAISSIER)
        utilisateur.is_active = False
        utilisateur.save()
        self.assertFalse(self.client.login(username="inactif1", password="motdepasse123"))


class ComptesDeDemonstrationTest(TestCase):
    @override_settings(DEBUG=True)
    def test_cree_un_compte_connectable_par_role_et_peut_etre_relance(self):
        call_command("creer_comptes_test", verbosity=0)
        call_command("creer_comptes_test", verbosity=0)

        comptes_attendus = {
            "demo_administrateur": ("Demo-Admin-2026!", roles.ADMINISTRATEUR),
            "demo_pharmacien": ("Demo-Pharmacien-2026!", roles.PHARMACIEN),
            "demo_stock": ("Demo-Stock-2026!", roles.GESTIONNAIRE_STOCK),
            "demo_caissier": ("Demo-Caissier-2026!", roles.CAISSIER),
            "demo_gestion": ("Demo-Gestion-2026!", roles.RESPONSABLE_GESTION),
        }
        self.assertEqual(Utilisateur.objects.filter(username__in=comptes_attendus).count(), 5)
        for identifiant, (mot_de_passe, role) in comptes_attendus.items():
            compte = Utilisateur.objects.get(username=identifiant)
            self.assertTrue(compte.check_password(mot_de_passe))
            self.assertEqual(compte.roles, [role])
            self.assertFalse(compte.is_staff)
            self.assertFalse(compte.is_superuser)
            self.assertTrue(self.client.login(username=identifiant, password=mot_de_passe))
            self.client.logout()

    @override_settings(DEBUG=False)
    def test_refuse_la_creation_hors_mode_debug(self):
        with self.assertRaises(CommandError):
            call_command("creer_comptes_test")
        self.assertFalse(Utilisateur.objects.filter(username__startswith="demo_").exists())
```

## Fichier `rapports/tests.py`

```python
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
```

## Fichier `achats/tests.py`

```python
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
```

## Fichier `stock/tests.py`

```python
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
```

## Fichier `ventes/tests.py`

```python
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
```

## Fichier `medicaments/tests.py`

```python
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
```

## Fichier `clients/tests.py`

```python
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
```

## Fichier `utilisateurs/tests.py`

```python
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import CommandError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from utilisateurs import roles

Utilisateur = get_user_model()


class RolesEtPermissionsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("creer_roles", verbosity=0)

    def creer(self, nom, role):
        utilisateur = Utilisateur.objects.create_user(nom, f"{nom}@exemple.mg", "motdepasse123")
        utilisateur.groups.add(Group.objects.get(name=role))
        return utilisateur

    def test_cinq_roles_crees(self):
        self.assertEqual(Group.objects.count(), 5)

    def test_visiteur_anonyme_redirige_vers_connexion(self):
        reponse = self.client.get(reverse("utilisateurs:liste"))
        self.assertRedirects(reponse, f"{reverse('utilisateurs:connexion')}?next={reverse('utilisateurs:liste')}")

    def test_connexion_utilise_le_gabarit_dedie_et_le_bon_lien_oubli(self):
        reponse = self.client.get(reverse("utilisateurs:connexion"))
        self.assertTemplateUsed(reponse, "registration/login.html")
        self.assertTemplateUsed(reponse, "base_connexion.html")
        self.assertContains(reponse, reverse("utilisateurs:reinitialisation"))
        self.assertNotContains(reponse, "menuLateral")

    def test_caissier_acces_interdit_a_la_liste_des_utilisateurs(self):
        self.client.force_login(self.creer("caissier1", roles.CAISSIER))
        self.assertEqual(self.client.get(reverse("utilisateurs:liste")).status_code, 403)

    def test_administrateur_acces_autorise(self):
        self.client.force_login(self.creer("admin1", roles.ADMINISTRATEUR))
        self.assertEqual(self.client.get(reverse("utilisateurs:liste")).status_code, 200)

    def test_permissions_du_caissier(self):
        caissier = self.creer("caissier2", roles.CAISSIER)
        self.assertTrue(caissier.has_perm("ventes.add_vente"))
        self.assertFalse(caissier.has_perm("achats.valider_commande"))
        self.assertFalse(caissier.has_perm("medicaments.delete_medicament"))

    def test_mot_de_passe_jamais_en_clair(self):
        utilisateur = self.creer("hache1", roles.CAISSIER)
        self.assertNotEqual(utilisateur.password, "motdepasse123")
        self.assertTrue(utilisateur.check_password("motdepasse123"))

    def test_compte_desactive_ne_peut_pas_se_connecter(self):
        utilisateur = self.creer("inactif1", roles.CAISSIER)
        utilisateur.is_active = False
        utilisateur.save()
        self.assertFalse(self.client.login(username="inactif1", password="motdepasse123"))


class ComptesDeDemonstrationTest(TestCase):
    @override_settings(DEBUG=True)
    def test_cree_un_compte_connectable_par_role_et_peut_etre_relance(self):
        call_command("creer_comptes_test", verbosity=0)
        call_command("creer_comptes_test", verbosity=0)

        comptes_attendus = {
            "demo_administrateur": ("Demo-Admin-2026!", roles.ADMINISTRATEUR),
            "demo_pharmacien": ("Demo-Pharmacien-2026!", roles.PHARMACIEN),
            "demo_stock": ("Demo-Stock-2026!", roles.GESTIONNAIRE_STOCK),
            "demo_caissier": ("Demo-Caissier-2026!", roles.CAISSIER),
            "demo_gestion": ("Demo-Gestion-2026!", roles.RESPONSABLE_GESTION),
        }
        self.assertEqual(Utilisateur.objects.filter(username__in=comptes_attendus).count(), 5)
        for identifiant, (mot_de_passe, role) in comptes_attendus.items():
            compte = Utilisateur.objects.get(username=identifiant)
            self.assertTrue(compte.check_password(mot_de_passe))
            self.assertEqual(compte.roles, [role])
            self.assertFalse(compte.is_staff)
            self.assertFalse(compte.is_superuser)
            self.assertTrue(self.client.login(username=identifiant, password=mot_de_passe))
            self.client.logout()

    @override_settings(DEBUG=False)
    def test_refuse_la_creation_hors_mode_debug(self):
        with self.assertRaises(CommandError):
            call_command("creer_comptes_test")
        self.assertFalse(Utilisateur.objects.filter(username__startswith="demo_").exists())
```

## Fichier `rapports/tests.py`

```python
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
```
