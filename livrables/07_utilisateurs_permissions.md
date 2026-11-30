# 7. Utilisateurs et permissions

Le modèle utilisateur est dans utilisateurs/models.py. Il utilise l'authentification Django.

Les rôles sont définis dans utilisateurs/roles.py :

- Administrateur ;
- Pharmacien responsable ;
- Gestionnaire de stock ;
- Caissier ;
- Responsable de gestion.

Les pages vérifient les permissions avant de permettre une action. On peut désactiver un compte au lieu de supprimer l'historique.

Pour créer les comptes de test :

```powershell
python manage.py creer_comptes_test
```

## Fichier `utilisateurs/models.py`

```python
from django.contrib.auth.models import AbstractUser
from django.db import models


class Utilisateur(AbstractUser):

    email = models.EmailField("adresse e-mail", unique=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        ordering = ["username"]
        permissions = [
            ("voir_tableau_de_bord", "Peut voir le tableau de bord"),
            ("voir_statistiques", "Peut voir les statistiques et les recettes"),
            ("voir_rapports", "Peut générer les rapports PDF"),
        ]

    @property
    def roles(self):
        return [groupe.name for groupe in self.groups.all()]

    def __str__(self):
        return self.get_full_name() or self.username
```

## Fichier `utilisateurs/roles.py`

```python

ADMINISTRATEUR = "Administrateur"
PHARMACIEN = "Pharmacien responsable"
GESTIONNAIRE_STOCK = "Gestionnaire de stock"
CAISSIER = "Caissier"
RESPONSABLE_GESTION = "Responsable de gestion"


def _p(app, modele, *actions):
    return [f"{app}.{action}_{modele}" for action in actions]


LECTURE_CATALOGUE = (
    _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
    + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
)
LECTURE_ACHATS = (
    _p("achats", "commandeachat", "view") + _p("achats", "ligneachat", "view")
    + _p("achats", "receptionachat", "view") + _p("achats", "lignereception", "view")
)
LECTURE_STOCK = _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
LECTURE_VENTES = (
    _p("ventes", "vente", "view") + _p("ventes", "lignevente", "view")
    + _p("ventes", "paiement", "view") + _p("ventes", "retourvente", "view")
    + _p("ventes", "ligneretour", "view")
)
TABLEAU_DE_BORD = ["utilisateurs.voir_tableau_de_bord"]
RAPPORTS = ["utilisateurs.voir_statistiques", "utilisateurs.voir_rapports"]

ROLES = {
    ADMINISTRATEUR: (
        _p("utilisateurs", "utilisateur", "add", "change", "view")
        + _p("coeur", "journalaudit", "view")
        + _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("clients", "client", "add", "change", "view")
        + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
    PHARMACIEN: (
        _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
        + _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
        + ["stock.bloquer_lot", "stock.corriger_stock"]
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + _p("ventes", "vente", "add", "view") + ["ventes.annuler_vente"]
        + _p("ventes", "lignevente", "view") + _p("ventes", "paiement", "view")
        + _p("ventes", "retourvente", "add", "view") + _p("ventes", "ligneretour", "add", "view")
        + TABLEAU_DE_BORD + ["utilisateurs.voir_rapports"]
    ),
    GESTIONNAIRE_STOCK: (
        _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + LECTURE_STOCK + ["stock.corriger_stock"]
        + TABLEAU_DE_BORD
    ),
    CAISSIER: (
        _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("stock", "lotstock", "view")
        + _p("clients", "client", "add", "change", "view")
        + _p("ventes", "vente", "add", "change", "view")
        + _p("ventes", "lignevente", "add", "change", "delete", "view")
        + _p("ventes", "paiement", "add", "view")
        + TABLEAU_DE_BORD
    ),
    RESPONSABLE_GESTION: (
        LECTURE_CATALOGUE + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
}
```

## Fichier `utilisateurs/views.py`

```python
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from coeur.audit import enregistrer_audit
from coeur.models import JournalAudit

from .forms import UtilisateurCreationForm, UtilisateurModificationForm
from .models import Utilisateur


@login_required
@permission_required("utilisateurs.view_utilisateur", raise_exception=True)
def liste_utilisateurs(request):
    recherche = request.GET.get("q", "").strip()
    utilisateurs = Utilisateur.objects.prefetch_related("groups")
    if recherche:
        utilisateurs = utilisateurs.filter(
            Q(username__icontains=recherche) | Q(first_name__icontains=recherche)
            | Q(last_name__icontains=recherche) | Q(email__icontains=recherche)
        )
    page = Paginator(utilisateurs, settings.LIGNES_PAR_PAGE).get_page(request.GET.get("page"))
    return render(request, "utilisateurs/liste.html", {"page": page, "recherche": recherche})


@login_required
@permission_required("utilisateurs.add_utilisateur", raise_exception=True)
def creer_utilisateur(request):
    formulaire = UtilisateurCreationForm(request.POST or None)
    if request.method == "POST" and formulaire.is_valid():
        utilisateur = formulaire.save()
        enregistrer_audit(request.user, JournalAudit.CREATION, utilisateur,
                          f"Création du compte {utilisateur.username}.", request)
        messages.success(request, "Le compte a été créé.")
        return redirect("utilisateurs:liste")
    return render(request, "utilisateurs/formulaire.html", {"formulaire": formulaire, "titre": "Nouvel utilisateur"})


@login_required
@permission_required("utilisateurs.change_utilisateur", raise_exception=True)
def modifier_utilisateur(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    formulaire = UtilisateurModificationForm(request.POST or None, instance=utilisateur)
    if request.method == "POST" and formulaire.is_valid():
        if utilisateur == request.user and not formulaire.cleaned_data["is_active"]:
            formulaire.add_error("is_active", "Vous ne pouvez pas désactiver votre propre compte.")
        else:
            formulaire.save()
            enregistrer_audit(request.user, JournalAudit.MODIFICATION, utilisateur,
                              f"Modification du compte {utilisateur.username}.", request)
            messages.success(request, "Le compte a été modifié.")
            return redirect("utilisateurs:liste")
    return render(request, "utilisateurs/formulaire.html",
                  {"formulaire": formulaire, "titre": f"Modifier {utilisateur.username}"})


@login_required
@permission_required("utilisateurs.change_utilisateur", raise_exception=True)
@require_POST
def basculer_activation(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    if utilisateur == request.user:
        messages.error(request, "Vous ne pouvez pas désactiver votre propre compte.")
        return redirect("utilisateurs:liste")
    utilisateur.is_active = not utilisateur.is_active
    utilisateur.save(update_fields=["is_active"])
    etat = "activé" if utilisateur.is_active else "désactivé"
    enregistrer_audit(request.user, JournalAudit.MODIFICATION, utilisateur,
                      f"Compte {utilisateur.username} {etat}.", request)
    messages.success(request, f"Le compte a été {etat}.")
    return redirect("utilisateurs:liste")
```

## Fichier `utilisateurs/management/commands/creer_roles.py`

```python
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
```

## Fichier `utilisateurs/models.py`

```python
from django.contrib.auth.models import AbstractUser
from django.db import models


class Utilisateur(AbstractUser):

    email = models.EmailField("adresse e-mail", unique=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        ordering = ["username"]
        permissions = [
            ("voir_tableau_de_bord", "Peut voir le tableau de bord"),
            ("voir_statistiques", "Peut voir les statistiques et les recettes"),
            ("voir_rapports", "Peut générer les rapports PDF"),
        ]

    @property
    def roles(self):
        return [groupe.name for groupe in self.groups.all()]

    def __str__(self):
        return self.get_full_name() or self.username
```

## Fichier `utilisateurs/roles.py`

```python

ADMINISTRATEUR = "Administrateur"
PHARMACIEN = "Pharmacien responsable"
GESTIONNAIRE_STOCK = "Gestionnaire de stock"
CAISSIER = "Caissier"
RESPONSABLE_GESTION = "Responsable de gestion"


def _p(app, modele, *actions):
    return [f"{app}.{action}_{modele}" for action in actions]


LECTURE_CATALOGUE = (
    _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
    + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
)
LECTURE_ACHATS = (
    _p("achats", "commandeachat", "view") + _p("achats", "ligneachat", "view")
    + _p("achats", "receptionachat", "view") + _p("achats", "lignereception", "view")
)
LECTURE_STOCK = _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
LECTURE_VENTES = (
    _p("ventes", "vente", "view") + _p("ventes", "lignevente", "view")
    + _p("ventes", "paiement", "view") + _p("ventes", "retourvente", "view")
    + _p("ventes", "ligneretour", "view")
)
TABLEAU_DE_BORD = ["utilisateurs.voir_tableau_de_bord"]
RAPPORTS = ["utilisateurs.voir_statistiques", "utilisateurs.voir_rapports"]

ROLES = {
    ADMINISTRATEUR: (
        _p("utilisateurs", "utilisateur", "add", "change", "view")
        + _p("coeur", "journalaudit", "view")
        + _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("clients", "client", "add", "change", "view")
        + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
    PHARMACIEN: (
        _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
        + _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
        + ["stock.bloquer_lot", "stock.corriger_stock"]
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + _p("ventes", "vente", "add", "view") + ["ventes.annuler_vente"]
        + _p("ventes", "lignevente", "view") + _p("ventes", "paiement", "view")
        + _p("ventes", "retourvente", "add", "view") + _p("ventes", "ligneretour", "add", "view")
        + TABLEAU_DE_BORD + ["utilisateurs.voir_rapports"]
    ),
    GESTIONNAIRE_STOCK: (
        _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + LECTURE_STOCK + ["stock.corriger_stock"]
        + TABLEAU_DE_BORD
    ),
    CAISSIER: (
        _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("stock", "lotstock", "view")
        + _p("clients", "client", "add", "change", "view")
        + _p("ventes", "vente", "add", "change", "view")
        + _p("ventes", "lignevente", "add", "change", "delete", "view")
        + _p("ventes", "paiement", "add", "view")
        + TABLEAU_DE_BORD
    ),
    RESPONSABLE_GESTION: (
        LECTURE_CATALOGUE + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
}
```

## Fichier `utilisateurs/views.py`

```python
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from coeur.audit import enregistrer_audit
from coeur.models import JournalAudit

from .forms import UtilisateurCreationForm, UtilisateurModificationForm
from .models import Utilisateur


@login_required
@permission_required("utilisateurs.view_utilisateur", raise_exception=True)
def liste_utilisateurs(request):
    recherche = request.GET.get("q", "").strip()
    utilisateurs = Utilisateur.objects.prefetch_related("groups")
    if recherche:
        utilisateurs = utilisateurs.filter(
            Q(username__icontains=recherche) | Q(first_name__icontains=recherche)
            | Q(last_name__icontains=recherche) | Q(email__icontains=recherche)
        )
    page = Paginator(utilisateurs, settings.LIGNES_PAR_PAGE).get_page(request.GET.get("page"))
    return render(request, "utilisateurs/liste.html", {"page": page, "recherche": recherche})


@login_required
@permission_required("utilisateurs.add_utilisateur", raise_exception=True)
def creer_utilisateur(request):
    formulaire = UtilisateurCreationForm(request.POST or None)
    if request.method == "POST" and formulaire.is_valid():
        utilisateur = formulaire.save()
        enregistrer_audit(request.user, JournalAudit.CREATION, utilisateur,
                          f"Création du compte {utilisateur.username}.", request)
        messages.success(request, "Le compte a été créé.")
        return redirect("utilisateurs:liste")
    return render(request, "utilisateurs/formulaire.html", {"formulaire": formulaire, "titre": "Nouvel utilisateur"})


@login_required
@permission_required("utilisateurs.change_utilisateur", raise_exception=True)
def modifier_utilisateur(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    formulaire = UtilisateurModificationForm(request.POST or None, instance=utilisateur)
    if request.method == "POST" and formulaire.is_valid():
        if utilisateur == request.user and not formulaire.cleaned_data["is_active"]:
            formulaire.add_error("is_active", "Vous ne pouvez pas désactiver votre propre compte.")
        else:
            formulaire.save()
            enregistrer_audit(request.user, JournalAudit.MODIFICATION, utilisateur,
                              f"Modification du compte {utilisateur.username}.", request)
            messages.success(request, "Le compte a été modifié.")
            return redirect("utilisateurs:liste")
    return render(request, "utilisateurs/formulaire.html",
                  {"formulaire": formulaire, "titre": f"Modifier {utilisateur.username}"})


@login_required
@permission_required("utilisateurs.change_utilisateur", raise_exception=True)
@require_POST
def basculer_activation(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    if utilisateur == request.user:
        messages.error(request, "Vous ne pouvez pas désactiver votre propre compte.")
        return redirect("utilisateurs:liste")
    utilisateur.is_active = not utilisateur.is_active
    utilisateur.save(update_fields=["is_active"])
    etat = "activé" if utilisateur.is_active else "désactivé"
    enregistrer_audit(request.user, JournalAudit.MODIFICATION, utilisateur,
                      f"Compte {utilisateur.username} {etat}.", request)
    messages.success(request, f"Le compte a été {etat}.")
    return redirect("utilisateurs:liste")
```

## Fichier `utilisateurs/management/commands/creer_roles.py`

```python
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
```

## Fichier `utilisateurs/models.py`

```python
from django.contrib.auth.models import AbstractUser
from django.db import models


class Utilisateur(AbstractUser):

    email = models.EmailField("adresse e-mail", unique=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        ordering = ["username"]
        permissions = [
            ("voir_tableau_de_bord", "Peut voir le tableau de bord"),
            ("voir_statistiques", "Peut voir les statistiques et les recettes"),
            ("voir_rapports", "Peut générer les rapports PDF"),
        ]

    @property
    def roles(self):
        return [groupe.name for groupe in self.groups.all()]

    def __str__(self):
        return self.get_full_name() or self.username
```

## Fichier `utilisateurs/roles.py`

```python

ADMINISTRATEUR = "Administrateur"
PHARMACIEN = "Pharmacien responsable"
GESTIONNAIRE_STOCK = "Gestionnaire de stock"
CAISSIER = "Caissier"
RESPONSABLE_GESTION = "Responsable de gestion"


def _p(app, modele, *actions):
    return [f"{app}.{action}_{modele}" for action in actions]


LECTURE_CATALOGUE = (
    _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
    + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
)
LECTURE_ACHATS = (
    _p("achats", "commandeachat", "view") + _p("achats", "ligneachat", "view")
    + _p("achats", "receptionachat", "view") + _p("achats", "lignereception", "view")
)
LECTURE_STOCK = _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
LECTURE_VENTES = (
    _p("ventes", "vente", "view") + _p("ventes", "lignevente", "view")
    + _p("ventes", "paiement", "view") + _p("ventes", "retourvente", "view")
    + _p("ventes", "ligneretour", "view")
)
TABLEAU_DE_BORD = ["utilisateurs.voir_tableau_de_bord"]
RAPPORTS = ["utilisateurs.voir_statistiques", "utilisateurs.voir_rapports"]

ROLES = {
    ADMINISTRATEUR: (
        _p("utilisateurs", "utilisateur", "add", "change", "view")
        + _p("coeur", "journalaudit", "view")
        + _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("clients", "client", "add", "change", "view")
        + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
    PHARMACIEN: (
        _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
        + _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
        + ["stock.bloquer_lot", "stock.corriger_stock"]
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + _p("ventes", "vente", "add", "view") + ["ventes.annuler_vente"]
        + _p("ventes", "lignevente", "view") + _p("ventes", "paiement", "view")
        + _p("ventes", "retourvente", "add", "view") + _p("ventes", "ligneretour", "add", "view")
        + TABLEAU_DE_BORD + ["utilisateurs.voir_rapports"]
    ),
    GESTIONNAIRE_STOCK: (
        _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + LECTURE_STOCK + ["stock.corriger_stock"]
        + TABLEAU_DE_BORD
    ),
    CAISSIER: (
        _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("stock", "lotstock", "view")
        + _p("clients", "client", "add", "change", "view")
        + _p("ventes", "vente", "add", "change", "view")
        + _p("ventes", "lignevente", "add", "change", "delete", "view")
        + _p("ventes", "paiement", "add", "view")
        + TABLEAU_DE_BORD
    ),
    RESPONSABLE_GESTION: (
        LECTURE_CATALOGUE + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
}
```

## Fichier `utilisateurs/views.py`

```python
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from coeur.audit import enregistrer_audit
from coeur.models import JournalAudit

from .forms import UtilisateurCreationForm, UtilisateurModificationForm
from .models import Utilisateur


@login_required
@permission_required("utilisateurs.view_utilisateur", raise_exception=True)
def liste_utilisateurs(request):
    recherche = request.GET.get("q", "").strip()
    utilisateurs = Utilisateur.objects.prefetch_related("groups")
    if recherche:
        utilisateurs = utilisateurs.filter(
            Q(username__icontains=recherche) | Q(first_name__icontains=recherche)
            | Q(last_name__icontains=recherche) | Q(email__icontains=recherche)
        )
    page = Paginator(utilisateurs, settings.LIGNES_PAR_PAGE).get_page(request.GET.get("page"))
    return render(request, "utilisateurs/liste.html", {"page": page, "recherche": recherche})


@login_required
@permission_required("utilisateurs.add_utilisateur", raise_exception=True)
def creer_utilisateur(request):
    formulaire = UtilisateurCreationForm(request.POST or None)
    if request.method == "POST" and formulaire.is_valid():
        utilisateur = formulaire.save()
        enregistrer_audit(request.user, JournalAudit.CREATION, utilisateur,
                          f"Création du compte {utilisateur.username}.", request)
        messages.success(request, "Le compte a été créé.")
        return redirect("utilisateurs:liste")
    return render(request, "utilisateurs/formulaire.html", {"formulaire": formulaire, "titre": "Nouvel utilisateur"})


@login_required
@permission_required("utilisateurs.change_utilisateur", raise_exception=True)
def modifier_utilisateur(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    formulaire = UtilisateurModificationForm(request.POST or None, instance=utilisateur)
    if request.method == "POST" and formulaire.is_valid():
        if utilisateur == request.user and not formulaire.cleaned_data["is_active"]:
            formulaire.add_error("is_active", "Vous ne pouvez pas désactiver votre propre compte.")
        else:
            formulaire.save()
            enregistrer_audit(request.user, JournalAudit.MODIFICATION, utilisateur,
                              f"Modification du compte {utilisateur.username}.", request)
            messages.success(request, "Le compte a été modifié.")
            return redirect("utilisateurs:liste")
    return render(request, "utilisateurs/formulaire.html",
                  {"formulaire": formulaire, "titre": f"Modifier {utilisateur.username}"})


@login_required
@permission_required("utilisateurs.change_utilisateur", raise_exception=True)
@require_POST
def basculer_activation(request, pk):
    utilisateur = get_object_or_404(Utilisateur, pk=pk)
    if utilisateur == request.user:
        messages.error(request, "Vous ne pouvez pas désactiver votre propre compte.")
        return redirect("utilisateurs:liste")
    utilisateur.is_active = not utilisateur.is_active
    utilisateur.save(update_fields=["is_active"])
    etat = "activé" if utilisateur.is_active else "désactivé"
    enregistrer_audit(request.user, JournalAudit.MODIFICATION, utilisateur,
                      f"Compte {utilisateur.username} {etat}.", request)
    messages.success(request, f"Le compte a été {etat}.")
    return redirect("utilisateurs:liste")
```

## Fichier `utilisateurs/management/commands/creer_roles.py`

```python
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
```
