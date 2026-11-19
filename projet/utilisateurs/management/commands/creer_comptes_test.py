from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction

from utilisateurs.roles import (
    ADMINISTRATEUR,
    CAISSIER,
    GESTIONNAIRE_STOCK,
    PHARMACIEN,
    RESPONSABLE_GESTION,
)


COMPTES_TEST = (
    ("demo_administrateur", "demo.administrateur@pharmagest.test", "Demo-Admin-2026!", "Démo", "Administrateur", ADMINISTRATEUR),
    ("demo_pharmacien", "demo.pharmacien@pharmagest.test", "Demo-Pharmacien-2026!", "Démo", "Pharmacien", PHARMACIEN),
    ("demo_stock", "demo.stock@pharmagest.test", "Demo-Stock-2026!", "Démo", "Gestionnaire stock", GESTIONNAIRE_STOCK),
    ("demo_caissier", "demo.caissier@pharmagest.test", "Demo-Caissier-2026!", "Démo", "Caissier", CAISSIER),
    ("demo_gestion", "demo.gestion@pharmagest.test", "Demo-Gestion-2026!", "Démo", "Responsable gestion", RESPONSABLE_GESTION),
)


class Command(BaseCommand):
    help = "Crée les comptes de démonstration PharmaGest (réservé au mode DEBUG)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("La création des comptes de démonstration est interdite hors du mode DEBUG.")

        utilisateur = get_user_model()
        for identifiant, email, *_ in COMPTES_TEST:
            existant = utilisateur.objects.filter(username=identifiant).first()
            if existant and existant.email != email:
                raise CommandError(
                    f"« {identifiant} » existe déjà avec une autre adresse e-mail; aucun compte n'a été modifié."
                )
            if utilisateur.objects.filter(email=email).exclude(username=identifiant).exists():
                raise CommandError(
                    f"« {email} » est déjà utilisée par un autre compte; aucun compte n'a été modifié."
                )

        with transaction.atomic():
            call_command("creer_roles", verbosity=0)
            for identifiant, email, mot_de_passe, prenom, nom, role in COMPTES_TEST:
                compte, _ = utilisateur.objects.get_or_create(
                    username=identifiant,
                    defaults={"email": email, "first_name": prenom, "last_name": nom},
                )
                compte.email = email
                compte.first_name = prenom
                compte.last_name = nom
                compte.is_active = True
                compte.is_staff = False
                compte.is_superuser = False
                compte.set_password(mot_de_passe)
                compte.save()
                compte.groups.set([Group.objects.get(name=role)])
                self.stdout.write(self.style.SUCCESS(f"Compte « {identifiant} » prêt ({role})."))
