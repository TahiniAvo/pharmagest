from django.contrib.auth import get_user_model
from django.test import TestCase

from coeur.exceptions import ErreurMetier
from coeur.models import JournalAudit, enregistrer_audit
from ventes.models import Vente


class NumerotationEtHistoriqueTest(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user("caisse", "caisse@exemple.mg", "motdepasse123")

    def test_numero_genere_automatiquement(self):
        vente = Vente.objects.create(utilisateur=self.utilisateur)
        self.assertTrue(vente.numero.startswith("VEN-"))

    def test_vente_non_supprimable(self):
        vente = Vente.objects.create(utilisateur=self.utilisateur)
        with self.assertRaises(ErreurMetier):
            vente.delete()

    def test_journal_audit_non_modifiable(self):
        entree = JournalAudit.objects.create(action=JournalAudit.AUTRE, description="test")
        entree.description = "modifié"
        with self.assertRaises(ErreurMetier):
            entree.save()
        with self.assertRaises(ErreurMetier):
            entree.delete()

    def test_audit_avec_description_en_troisieme_argument(self):
        entree = enregistrer_audit(self.utilisateur, JournalAudit.CREATION, "Médicament créé")
        self.assertEqual(entree.description, "Médicament créé")
        self.assertEqual(entree.modele, "")

    def test_audit_avec_objet_en_troisieme_argument(self):
        entree = enregistrer_audit(self.utilisateur, JournalAudit.CREATION, self.utilisateur, "Compte créé")
        self.assertEqual(entree.objet_id, str(self.utilisateur.pk))
        self.assertEqual(entree.description, "Compte créé")