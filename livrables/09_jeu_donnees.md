# 9. Jeu de données fictives

Pour charger les données de démonstration :

```powershell
python manage.py charger_donnees_demo
```

La commande est dans utilisateurs/management/commands/charger_donnees_demo.py.

Elle crée des catégories, médicaments, fournisseurs, clients, achats, réceptions, lots et ventes fictifs. Elle crée aussi cinq comptes de démonstration.

Ces données sont seulement pour les tests. Elles ne doivent pas être utilisées dans une vraie pharmacie.

## Fichier `utilisateurs/management/commands/charger_donnees_demo.py`

```python
from datetime import timedelta
from decimal import Decimal
import uuid

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone

from achats import services as achats_services
from achats.models import CommandeAchat, LigneAchat
from clients.models import Client
from fournisseurs.models import Fournisseur
from medicaments.models import Categorie, Medicament
from utilisateurs.models import Utilisateur
from ventes import services as ventes_services
from ventes.models import Vente


class Command(BaseCommand):
    help = "Charge un jeu fictif reproductible de données PharmaGest en mode DEBUG."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Le jeu de données fictives est réservé au mode DEBUG.")

        call_command("creer_comptes_test", verbosity=0)
        utilisateur = Utilisateur.objects.get(username="demo_stock")
        caissier = Utilisateur.objects.get(username="demo_caissier")
        aujourd_hui = timezone.localdate()

        with transaction.atomic():
            categories = {}
            for nom in ("Antalgiques", "Vitamines", "Antiseptiques", "Antibiotiques"):
                categories[nom], _ = Categorie.objects.get_or_create(nom=nom)

            fournisseur, _ = Fournisseur.objects.get_or_create(
                nom="Laboratoires Demo Madagascar",
                defaults={
                    "adresse": "Zone industrielle, Antananarivo",
                    "telephone": "+261 20 00 000 00",
                    "email": "contact@demo.mg",
                    "numero_fiscal": "NIF-DEMO-001",
                    "contact_principal": "Rasoanaivo Jean",
                },
            )
            client, _ = Client.objects.get_or_create(
                nom="Rakoto Hery",
                defaults={"telephone": "+261 34 00 000 01", "adresse": "Antananarivo"},
            )

            produits = (
                ("Paracétamol", "Antalgiques", "comprime", "500 mg", "LABO Demo", "PCT500", "100", "150", 10),
                ("Ibuprofène", "Antalgiques", "comprime", "400 mg", "LABO Demo", "IBU400", "120", "180", 8),
                ("Vitamine C", "Vitamines", "comprime", "1 g", "Santé Plus", "VITC1G", "200", "300", 12),
                ("Bétadine", "Antiseptiques", "pommade", "10 %", "MediCare", "BET10", "350", "500", 5),
                ("Amoxicilline", "Antibiotiques", "gelule", "500 mg", "PharmaLab", "AMX500", "600", "850", 6),
            )

            medicaments = []
            for nom, categorie, forme, dosage, laboratoire, code, achat, vente, seuil in produits:
                medicament, _ = Medicament.objects.get_or_create(
                    code_barres=code,
                    defaults={
                        "nom_commercial": nom,
                        "denomination_generique": nom,
                        "categorie": categories[categorie],
                        "forme": forme,
                        "dosage": dosage,
                        "laboratoire": laboratoire,
                        "prix_achat": Decimal(achat),
                        "prix_vente": Decimal(vente),
                        "seuil_alerte": seuil,
                    },
                )
                medicaments.append(medicament)

            if not CommandeAchat.objects.filter(note="Jeu de données de démonstration").exists():
                commande = CommandeAchat.objects.create(
                    fournisseur=fournisseur,
                    cree_par=utilisateur,
                    statut=achats_services.BROUILLON,
                    note="Jeu de données de démonstration",
                )
                for index, medicament in enumerate(medicaments, start=1):
                    LigneAchat.objects.create(
                        commande=commande,
                        medicament=medicament,
                        quantite_commandee=20 + index * 5,
                        prix_achat_unitaire=medicament.prix_achat,
                    )
                achats_services.valider_commande(commande, utilisateur)
                saisies = [{
                    "ligne_achat": ligne,
                    "quantite": ligne.quantite_commandee,
                    "numero_lot": f"DEMO-{index:02d}",
                    "date_peremption": aujourd_hui + timedelta(days=180 + index * 30),
                } for index, ligne in enumerate(commande.lignes.all(), start=1)]
                achats_services.enregistrer_reception(
                    commande, saisies, utilisateur, note="Réception fictive initiale")

            if not Vente.objects.filter(
                    cle_unicite=uuid.UUID("00000000-0000-0000-0000-000000000001")).exists():
                ventes_services.valider_vente(
                    [(medicaments[0], None, 2)],
                    caissier,
                    uuid.UUID("00000000-0000-0000-0000-000000000001"),
                    client=client,
                    mode="especes",
                    montant=medicaments[0].prix_vente * 2,
                )

        self.stdout.write(self.style.SUCCESS(
            "Jeu de données fictives chargé : 5 médicaments, fournisseurs, clients, achat, réception et vente."))
```

## Fichier `utilisateurs/management/commands/charger_donnees_demo.py`

```python
from datetime import timedelta
from decimal import Decimal
import uuid

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone

from achats import services as achats_services
from achats.models import CommandeAchat, LigneAchat
from clients.models import Client
from fournisseurs.models import Fournisseur
from medicaments.models import Categorie, Medicament
from utilisateurs.models import Utilisateur
from ventes import services as ventes_services
from ventes.models import Vente


class Command(BaseCommand):
    help = "Charge un jeu fictif reproductible de données PharmaGest en mode DEBUG."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Le jeu de données fictives est réservé au mode DEBUG.")

        call_command("creer_comptes_test", verbosity=0)
        utilisateur = Utilisateur.objects.get(username="demo_stock")
        caissier = Utilisateur.objects.get(username="demo_caissier")
        aujourd_hui = timezone.localdate()

        with transaction.atomic():
            categories = {}
            for nom in ("Antalgiques", "Vitamines", "Antiseptiques", "Antibiotiques"):
                categories[nom], _ = Categorie.objects.get_or_create(nom=nom)

            fournisseur, _ = Fournisseur.objects.get_or_create(
                nom="Laboratoires Demo Madagascar",
                defaults={
                    "adresse": "Zone industrielle, Antananarivo",
                    "telephone": "+261 20 00 000 00",
                    "email": "contact@demo.mg",
                    "numero_fiscal": "NIF-DEMO-001",
                    "contact_principal": "Rasoanaivo Jean",
                },
            )
            client, _ = Client.objects.get_or_create(
                nom="Rakoto Hery",
                defaults={"telephone": "+261 34 00 000 01", "adresse": "Antananarivo"},
            )

            produits = (
                ("Paracétamol", "Antalgiques", "comprime", "500 mg", "LABO Demo", "PCT500", "100", "150", 10),
                ("Ibuprofène", "Antalgiques", "comprime", "400 mg", "LABO Demo", "IBU400", "120", "180", 8),
                ("Vitamine C", "Vitamines", "comprime", "1 g", "Santé Plus", "VITC1G", "200", "300", 12),
                ("Bétadine", "Antiseptiques", "pommade", "10 %", "MediCare", "BET10", "350", "500", 5),
                ("Amoxicilline", "Antibiotiques", "gelule", "500 mg", "PharmaLab", "AMX500", "600", "850", 6),
            )

            medicaments = []
            for nom, categorie, forme, dosage, laboratoire, code, achat, vente, seuil in produits:
                medicament, _ = Medicament.objects.get_or_create(
                    code_barres=code,
                    defaults={
                        "nom_commercial": nom,
                        "denomination_generique": nom,
                        "categorie": categories[categorie],
                        "forme": forme,
                        "dosage": dosage,
                        "laboratoire": laboratoire,
                        "prix_achat": Decimal(achat),
                        "prix_vente": Decimal(vente),
                        "seuil_alerte": seuil,
                    },
                )
                medicaments.append(medicament)

            if not CommandeAchat.objects.filter(note="Jeu de données de démonstration").exists():
                commande = CommandeAchat.objects.create(
                    fournisseur=fournisseur,
                    cree_par=utilisateur,
                    statut=achats_services.BROUILLON,
                    note="Jeu de données de démonstration",
                )
                for index, medicament in enumerate(medicaments, start=1):
                    LigneAchat.objects.create(
                        commande=commande,
                        medicament=medicament,
                        quantite_commandee=20 + index * 5,
                        prix_achat_unitaire=medicament.prix_achat,
                    )
                achats_services.valider_commande(commande, utilisateur)
                saisies = [{
                    "ligne_achat": ligne,
                    "quantite": ligne.quantite_commandee,
                    "numero_lot": f"DEMO-{index:02d}",
                    "date_peremption": aujourd_hui + timedelta(days=180 + index * 30),
                } for index, ligne in enumerate(commande.lignes.all(), start=1)]
                achats_services.enregistrer_reception(
                    commande, saisies, utilisateur, note="Réception fictive initiale")

            if not Vente.objects.filter(
                    cle_unicite=uuid.UUID("00000000-0000-0000-0000-000000000001")).exists():
                ventes_services.valider_vente(
                    [(medicaments[0], None, 2)],
                    caissier,
                    uuid.UUID("00000000-0000-0000-0000-000000000001"),
                    client=client,
                    mode="especes",
                    montant=medicaments[0].prix_vente * 2,
                )

        self.stdout.write(self.style.SUCCESS(
            "Jeu de données fictives chargé : 5 médicaments, fournisseurs, clients, achat, réception et vente."))
```

## Fichier `utilisateurs/management/commands/charger_donnees_demo.py`

```python
from datetime import timedelta
from decimal import Decimal
import uuid

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone

from achats import services as achats_services
from achats.models import CommandeAchat, LigneAchat
from clients.models import Client
from fournisseurs.models import Fournisseur
from medicaments.models import Categorie, Medicament
from utilisateurs.models import Utilisateur
from ventes import services as ventes_services
from ventes.models import Vente


class Command(BaseCommand):
    help = "Charge un jeu fictif reproductible de données PharmaGest en mode DEBUG."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Le jeu de données fictives est réservé au mode DEBUG.")

        call_command("creer_comptes_test", verbosity=0)
        utilisateur = Utilisateur.objects.get(username="demo_stock")
        caissier = Utilisateur.objects.get(username="demo_caissier")
        aujourd_hui = timezone.localdate()

        with transaction.atomic():
            categories = {}
            for nom in ("Antalgiques", "Vitamines", "Antiseptiques", "Antibiotiques"):
                categories[nom], _ = Categorie.objects.get_or_create(nom=nom)

            fournisseur, _ = Fournisseur.objects.get_or_create(
                nom="Laboratoires Demo Madagascar",
                defaults={
                    "adresse": "Zone industrielle, Antananarivo",
                    "telephone": "+261 20 00 000 00",
                    "email": "contact@demo.mg",
                    "numero_fiscal": "NIF-DEMO-001",
                    "contact_principal": "Rasoanaivo Jean",
                },
            )
            client, _ = Client.objects.get_or_create(
                nom="Rakoto Hery",
                defaults={"telephone": "+261 34 00 000 01", "adresse": "Antananarivo"},
            )

            produits = (
                ("Paracétamol", "Antalgiques", "comprime", "500 mg", "LABO Demo", "PCT500", "100", "150", 10),
                ("Ibuprofène", "Antalgiques", "comprime", "400 mg", "LABO Demo", "IBU400", "120", "180", 8),
                ("Vitamine C", "Vitamines", "comprime", "1 g", "Santé Plus", "VITC1G", "200", "300", 12),
                ("Bétadine", "Antiseptiques", "pommade", "10 %", "MediCare", "BET10", "350", "500", 5),
                ("Amoxicilline", "Antibiotiques", "gelule", "500 mg", "PharmaLab", "AMX500", "600", "850", 6),
            )

            medicaments = []
            for nom, categorie, forme, dosage, laboratoire, code, achat, vente, seuil in produits:
                medicament, _ = Medicament.objects.get_or_create(
                    code_barres=code,
                    defaults={
                        "nom_commercial": nom,
                        "denomination_generique": nom,
                        "categorie": categories[categorie],
                        "forme": forme,
                        "dosage": dosage,
                        "laboratoire": laboratoire,
                        "prix_achat": Decimal(achat),
                        "prix_vente": Decimal(vente),
                        "seuil_alerte": seuil,
                    },
                )
                medicaments.append(medicament)

            if not CommandeAchat.objects.filter(note="Jeu de données de démonstration").exists():
                commande = CommandeAchat.objects.create(
                    fournisseur=fournisseur,
                    cree_par=utilisateur,
                    statut=achats_services.BROUILLON,
                    note="Jeu de données de démonstration",
                )
                for index, medicament in enumerate(medicaments, start=1):
                    LigneAchat.objects.create(
                        commande=commande,
                        medicament=medicament,
                        quantite_commandee=20 + index * 5,
                        prix_achat_unitaire=medicament.prix_achat,
                    )
                achats_services.valider_commande(commande, utilisateur)
                saisies = [{
                    "ligne_achat": ligne,
                    "quantite": ligne.quantite_commandee,
                    "numero_lot": f"DEMO-{index:02d}",
                    "date_peremption": aujourd_hui + timedelta(days=180 + index * 30),
                } for index, ligne in enumerate(commande.lignes.all(), start=1)]
                achats_services.enregistrer_reception(
                    commande, saisies, utilisateur, note="Réception fictive initiale")

            if not Vente.objects.filter(
                    cle_unicite=uuid.UUID("00000000-0000-0000-0000-000000000001")).exists():
                ventes_services.valider_vente(
                    [(medicaments[0], None, 2)],
                    caissier,
                    uuid.UUID("00000000-0000-0000-0000-000000000001"),
                    client=client,
                    mode="especes",
                    montant=medicaments[0].prix_vente * 2,
                )

        self.stdout.write(self.style.SUCCESS(
            "Jeu de données fictives chargé : 5 médicaments, fournisseurs, clients, achat, réception et vente."))
```
