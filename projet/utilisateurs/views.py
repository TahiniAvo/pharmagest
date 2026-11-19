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