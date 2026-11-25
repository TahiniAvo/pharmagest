import uuid

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from coeur.exceptions import ErreurMetier
from coeur.models import enregistrer_audit
from fournisseurs.models import Fournisseur
from stock.outils import acces, paginer
from . import services
from .forms import CommandeAchatForm, LigneAchatFormSet, ReceptionForm, ReceptionFormSet
from .models import CommandeAchat, LigneAchat, ReceptionAchat

STATUTS = [(services.BROUILLON, "Brouillon"), (services.COMMANDEE, "Commandée"),
           (services.PARTIELLE, "Partiellement réceptionnée"),
           (services.RECUE, "Entièrement réceptionnée"), (services.ANNULEE, "Annulée")]


                                                                        

@acces("achats.view_commandeachat")
def liste_commandes(requete):
    commandes = services.commandes_avec_total().select_related("fournisseur").order_by("-id")
    q = requete.GET.get("q", "").strip()
    statut = requete.GET.get("statut", "")
    fournisseur = requete.GET.get("fournisseur", "")
    if q:
        commandes = commandes.filter(
            Q(numero__icontains=q) | Q(fournisseur__nom__icontains=q))
    if statut:
        commandes = commandes.filter(statut=statut)
    if fournisseur.isdigit():
        commandes = commandes.filter(fournisseur_id=int(fournisseur))
    page, parametres = paginer(requete, commandes)
    return render(requete, "achats/liste.html", {
        "page": page, "parametres": parametres, "q": q, "statut": statut,
        "fournisseur": fournisseur, "statuts": STATUTS,
        "fournisseurs": Fournisseur.objects.order_by("nom")})


@acces("achats.view_commandeachat")
def detail_commande(requete, pk):
    commande = get_object_or_404(
        services.commandes_avec_total().select_related("fournisseur"), pk=pk)
    lignes = list(LigneAchat.objects.filter(commande=commande).select_related(
        "medicament").order_by("id"))
    for ligne in lignes:
        ligne.reste = ligne.quantite_commandee - ligne.quantite_recue
    receptions = ReceptionAchat.objects.filter(commande=commande).order_by("-id")
    return render(requete, "achats/detail.html", {
        "commande": commande, "lignes": lignes, "receptions": receptions})


@acces("achats.add_commandeachat")
def creer_commande(requete):
    commande = CommandeAchat()
    if requete.method == "POST":
        formulaire = CommandeAchatForm(requete.POST, instance=commande)
        formset = LigneAchatFormSet(requete.POST, instance=commande, prefix="lignes")
        if formulaire.is_valid() and formset.is_valid():
            with transaction.atomic():
                commande = formulaire.save(commit=False)
                commande.cree_par = requete.user
                commande.statut = services.BROUILLON
                commande.save()
                formset.instance = commande
                formset.save()
            enregistrer_audit(requete.user, "Création de commande", f"Commande {commande.numero}")
            messages.success(requete, "La commande a été enregistrée en brouillon.")
            return redirect("achats:detail", pk=commande.pk)
    else:
        formulaire = CommandeAchatForm(instance=commande)
        formset = LigneAchatFormSet(instance=commande, prefix="lignes")
    return render(requete, "achats/formulaire.html", {
        "form": formulaire, "formset": formset, "titre_page": "Nouvelle commande d'achat"})


@acces("achats.change_commandeachat")
def modifier_commande(requete, pk):
    commande = get_object_or_404(CommandeAchat, pk=pk)
    if commande.statut != services.BROUILLON:
        messages.error(requete, "Seule une commande en brouillon peut être modifiée.")
        return redirect("achats:detail", pk=pk)
    if requete.method == "POST":
        formulaire = CommandeAchatForm(requete.POST, instance=commande)
        formset = LigneAchatFormSet(requete.POST, instance=commande, prefix="lignes")
        if formulaire.is_valid() and formset.is_valid():
            with transaction.atomic():
                formulaire.save()
                formset.save()
            enregistrer_audit(requete.user, "Modification de commande", f"Commande {commande.numero}")
            messages.success(requete, "La commande a été modifiée.")
            return redirect("achats:detail", pk=pk)
    else:
        formulaire = CommandeAchatForm(instance=commande)
        formset = LigneAchatFormSet(instance=commande, prefix="lignes")
    return render(requete, "achats/formulaire.html", {
        "form": formulaire, "formset": formset,
        "titre_page": f"Modifier la commande {commande.numero}"})


@acces("achats.change_commandeachat")
@require_POST
def confirmer_commande(requete, pk):
    commande = get_object_or_404(CommandeAchat, pk=pk)
    try:
        services.valider_commande(commande, requete.user)
    except ErreurMetier as erreur:
        messages.error(requete, str(erreur))
    else:
        enregistrer_audit(requete.user, "Validation de commande", f"Commande {commande.numero}")
        messages.success(requete, "La commande est validée (le stock n'est pas modifié avant réception).")
    return redirect("achats:detail", pk=pk)


@acces("achats.change_commandeachat")
@require_POST
def annuler_commande(requete, pk):
    commande = get_object_or_404(CommandeAchat, pk=pk)
    try:
        services.annuler_commande(commande, requete.user)
    except ErreurMetier as erreur:
        messages.error(requete, str(erreur))
    else:
        enregistrer_audit(requete.user, "Annulation de commande", f"Commande {commande.numero}")
        messages.success(requete, "La commande a été annulée.")
    return redirect("achats:detail", pk=pk)


@acces("achats.delete_commandeachat")
@require_POST
def supprimer_commande(requete, pk):
    commande = get_object_or_404(CommandeAchat, pk=pk)
    if commande.statut != services.BROUILLON:
        messages.error(requete, "Seul un brouillon peut être supprimé ; annulez la commande sinon.")
        return redirect("achats:detail", pk=pk)
    numero = commande.numero
    commande.delete()
    enregistrer_audit(requete.user, "Suppression de brouillon", f"Commande {numero}")
    messages.success(requete, "Le brouillon a été supprimé.")
    return redirect("achats:liste")


                                                                         

@acces("achats.view_receptionachat")
def liste_receptions(requete):
    receptions = ReceptionAchat.objects.select_related(
        "commande", "commande__fournisseur", "recu_par").order_by("-id")
    page, parametres = paginer(requete, receptions)
    return render(requete, "achats/receptions.html", {"page": page, "parametres": parametres})


@acces("achats.add_receptionachat")
def creer_reception(requete, pk):
    commande = get_object_or_404(CommandeAchat, pk=pk)
    if commande.statut not in (services.COMMANDEE, services.PARTIELLE):
        messages.error(requete, "Cette commande n'est pas en attente de réception.")
        return redirect("achats:detail", pk=pk)

    cle_jeton = f"jeton_reception_{commande.pk}"
    lignes = [l for l in LigneAchat.objects.filter(commande=commande).select_related(
        "medicament").order_by("id") if l.quantite_commandee > l.quantite_recue]
    lignes_par_id = {l.pk: l for l in lignes}
    initial = [{"ligne_achat_id": l.pk, "quantite": l.quantite_commandee - l.quantite_recue}
               for l in lignes]

    if requete.method == "POST":
        jeton_envoye = requete.POST.get("jeton", "")
        if not jeton_envoye or jeton_envoye != requete.session.get(cle_jeton):
            messages.error(requete, "Ce formulaire a déjà été envoyé ou a expiré. "
                                    "Vérifiez l'état de la commande.")
            return redirect("achats:detail", pk=pk)
        formulaire = ReceptionForm(requete.POST)
        formset = ReceptionFormSet(requete.POST, initial=initial, prefix="lignes",
                                   form_kwargs={"commande": commande})
        if formulaire.is_valid() and formset.is_valid():
            saisies = []
            for f in formset:
                donnees = f.cleaned_data
                if donnees and donnees["quantite"] > 0:
                    saisies.append({
                        "ligne_achat": donnees["ligne"],
                        "quantite": donnees["quantite"],
                        "numero_lot": donnees["numero_lot"].strip(),
                        "date_peremption": donnees["date_peremption"]})
            try:
                reception = services.enregistrer_reception(
                    commande, saisies, requete.user, formulaire.cleaned_data["note"])
            except ErreurMetier as erreur:
                messages.error(requete, str(erreur))
            else:
                requete.session.pop(cle_jeton, None)                                
                enregistrer_audit(requete.user, "Enregistrement de réception",
                                  f"Réception {reception.numero}")
                messages.success(requete, "Réception enregistrée : le stock a été mis à jour.")
                return redirect("achats:reception_detail", pk=reception.pk)
    else:
        formulaire = ReceptionForm()
        formset = ReceptionFormSet(initial=initial, prefix="lignes",
                                   form_kwargs={"commande": commande})
        requete.session[cle_jeton] = uuid.uuid4().hex

    for f in formset:
        valeur = str(f["ligne_achat_id"].value())
        f.ligne = lignes_par_id.get(int(valeur)) if valeur.isdigit() else None
    return render(requete, "achats/reception_formulaire.html", {
        "commande": commande, "form": formulaire, "formset": formset,
        "jeton": requete.session.get(cle_jeton, "")})


@acces("achats.view_receptionachat")
def detail_reception(requete, pk):
    reception = get_object_or_404(
        ReceptionAchat.objects.select_related("commande", "commande__fournisseur", "recu_par"),
        pk=pk)
    lignes = reception.lignes.select_related("ligne_achat__medicament", "lot")
    return render(requete, "achats/reception_detail.html",
                  {"reception": reception, "lignes": lignes})