from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from achats.models import CommandeAchat
from achats.services import commandes_avec_total
from coeur.models import enregistrer_audit
from stock.outils import acces, paginer
from .forms import FournisseurForm
from .models import Fournisseur


@acces("fournisseurs.view_fournisseur")
def liste_fournisseurs(requete):
    q = requete.GET.get("q", "").strip()
    statut = requete.GET.get("statut", "")
    fournisseurs = Fournisseur.objects.order_by("nom")
    if q:
        fournisseurs = fournisseurs.filter(Q(nom__icontains=q) | Q(telephone__icontains=q))
    if statut == "actif":
        fournisseurs = fournisseurs.filter(actif=True)
    elif statut == "inactif":
        fournisseurs = fournisseurs.filter(actif=False)
    page, parametres = paginer(requete, fournisseurs)
    return render(requete, "fournisseurs/liste.html",
                  {"page": page, "parametres": parametres, "q": q, "statut": statut})


@acces("fournisseurs.view_fournisseur")
def detail_fournisseur(requete, pk):
    fournisseur = get_object_or_404(Fournisseur, pk=pk)
    commandes = list(commandes_avec_total().filter(fournisseur=fournisseur).order_by("-id"))
    valides = [c for c in commandes if c.statut != "annulee"]
    total_commande = sum(c.total_calcule for c in valides)
    total_recu = sum(c.recu_calcule for c in valides)
    return render(requete, "fournisseurs/detail.html", {
        "fournisseur": fournisseur, "commandes": commandes,
        "total_commande": total_commande, "total_recu": total_recu})


@acces("fournisseurs.add_fournisseur")
def creer_fournisseur(requete):
    if requete.method == "POST":
        formulaire = FournisseurForm(requete.POST)
        if formulaire.is_valid():
            fournisseur = formulaire.save()
            enregistrer_audit(requete.user, "Création de fournisseur", str(fournisseur))
            messages.success(requete, "Le fournisseur a été ajouté.")
            return redirect("fournisseurs:detail", pk=fournisseur.pk)
    else:
        formulaire = FournisseurForm(initial={"actif": True})
    return render(requete, "fournisseurs/formulaire.html",
                  {"form": formulaire, "titre_page": "Nouveau fournisseur"})


@acces("fournisseurs.change_fournisseur")
def modifier_fournisseur(requete, pk):
    fournisseur = get_object_or_404(Fournisseur, pk=pk)
    if requete.method == "POST":
        formulaire = FournisseurForm(requete.POST, instance=fournisseur)
        if formulaire.is_valid():
            formulaire.save()
            enregistrer_audit(requete.user, "Modification de fournisseur", str(fournisseur))
            messages.success(requete, "Le fournisseur a été modifié.")
            return redirect("fournisseurs:detail", pk=pk)
    else:
        formulaire = FournisseurForm(instance=fournisseur)
    return render(requete, "fournisseurs/formulaire.html",
                  {"form": formulaire, "titre_page": f"Modifier : {fournisseur.nom}"})


@acces("fournisseurs.change_fournisseur")
@require_POST
def basculer_fournisseur(requete, pk):
    fournisseur = get_object_or_404(Fournisseur, pk=pk)
    fournisseur.actif = not fournisseur.actif
    fournisseur.save(update_fields=["actif"])
    etat = "activé" if fournisseur.actif else "désactivé"
    enregistrer_audit(requete.user, "Statut de fournisseur", f"{fournisseur} {etat}")
    messages.success(requete, f"Le fournisseur a été {etat}.")
    return redirect("fournisseurs:detail", pk=pk)


@acces("fournisseurs.delete_fournisseur")
@require_POST
def supprimer_fournisseur(requete, pk):
    fournisseur = get_object_or_404(Fournisseur, pk=pk)
    if CommandeAchat.objects.filter(fournisseur=fournisseur).exists():
        messages.error(requete, "Ce fournisseur a un historique d'achats : désactivez-le plutôt.")
        return redirect("fournisseurs:detail", pk=pk)
    nom = str(fournisseur)
    fournisseur.delete()
    enregistrer_audit(requete.user, "Suppression de fournisseur", nom)
    messages.success(requete, "Le fournisseur a été supprimé.")
    return redirect("fournisseurs:liste")