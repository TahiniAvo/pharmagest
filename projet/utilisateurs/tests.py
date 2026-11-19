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