from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from utilisateurs.roles import ROLES


class Command(BaseCommand):
    help = "Crée (ou met à jour) les 5 rôles de PharmaGest avec leurs permissions."

    def handle(self, *args, **options):
        for nom_role, codes in ROLES.items():
            groupe, _ = Group.objects.get_or_create(name=nom_role)
            permissions = []
            for code in codes:
                application, codename = code.split(".")
                permissions.append(
                    Permission.objects.get(content_type__app_label=application, codename=codename)
                )
            groupe.permissions.set(permissions)
            self.stdout.write(self.style.SUCCESS(f"Rôle « {nom_role} » : {len(permissions)} permissions."))