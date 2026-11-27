import uuid

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from coeur.exceptions import ErreurMetier
from stock.outils import acces, paginer

from . import services
from .forms import (AjoutPanierForm, AnnulationForm, CodeBarresForm,
                    FiltreVentesForm, PaiementForm, RetourVenteForm,
                    ValidationVenteForm)
from .models import Paiement, RetourVente, Vente
from .services import Panier


                                                                           
@acces("ventes.add_vente")
def caisse(requete):
    panier = Panier(requete)
    texte = requete.GET.get("q", "").strip()
    resultats = services.chercher_medicaments(texte) if texte else []
    return render(requete, "ventes/caisse.html", {
        "texte": texte, "resultats": resultats,
        "lignes": panier.lignes(), "total": panier.total(),
        "formulaire_code": CodeBarresForm(),
    })


@acces("ventes.add_vente")
@require_POST
def ajouter_panier(requete):
    formulaire = AjoutPanierForm(requete.POST)
    if formulaire.is_valid():
        donnees = formulaire.cleaned_data
        try:
            Panier(requete).ajouter(donnees["medicament"], donnees["quantite"],
                                    donnees["lot"])
            messages.success(
                requete,
                f"« {donnees['medicament'].nom_commercial} » ajouté au panier.")
        except ErreurMetier as erreur:
            messages.error(requete, str(erreur))
    else:
        messages.error(requete, "Article invalide : vérifiez la quantité demandée.")
    return redirect("ventes:caisse")


@acces("ventes.add_vente")
@require_POST
def ajouter_code_barres(requete):
    formulaire = CodeBarresForm(requete.POST)
    if formulaire.is_valid():
        medicament = services.medicament_par_code_barres(formulaire.cleaned_data["code"])
        if medicament is None:
            messages.error(requete, "Aucun médicament actif ne correspond à ce code-barres.")
        else:
            try:
                Panier(requete).ajouter(medicament, 1)
                messages.success(
                    requete, f"« {medicament.nom_commercial} » ajouté au panier.")
            except ErreurMetier as erreur:
                messages.error(requete, str(erreur))
    return redirect("ventes:caisse")


@acces("ventes.add_vente")
@require_POST
def modifier_panier(requete, index):
    try:
        quantite = int(requete.POST.get("quantite", ""))
        Panier(requete).modifier(index, quantite)
    except ValueError:
        messages.error(requete, "Quantité invalide.")
    except ErreurMetier as erreur:
        messages.error(requete, str(erreur))
    return redirect("ventes:caisse")


@acces("ventes.add_vente")
@require_POST
def retirer_panier(requete, index):
    try:
        Panier(requete).retirer(index)
    except ErreurMetier as erreur:
        messages.error(requete, str(erreur))
    return redirect("ventes:caisse")


@acces("ventes.add_vente")
@require_POST
def vider_panier(requete):
    Panier(requete).vider()
    messages.info(requete, "Panier vidé.")
    return redirect("ventes:caisse")


@acces("ventes.add_vente")
def validation_vente(requete):
    panier = Panier(requete)
    if panier.est_vide():
        messages.warning(requete, "Le panier est vide.")
        return redirect("ventes:caisse")
    lignes = panier.lignes()
    total = panier.total()

    if requete.method == "POST":
        formulaire = ValidationVenteForm(requete.POST, total=total)
        if formulaire.is_valid():
            donnees = formulaire.cleaned_data
                                                                
            existante = Vente.objects.filter(cle_unicite=donnees["cle_unicite"]).first()
            if existante:
                panier.vider()
                messages.warning(requete, "Cette vente était déjà enregistrée.")
                return redirect("ventes:detail", pk=existante.pk)
            articles = [(l["medicament"], l["lot"], l["quantite"]) for l in lignes]
            try:
                vente = services.valider_vente(
                    articles, requete.user, donnees["cle_unicite"],
                    donnees["client"], donnees["mode_paiement"],
                    donnees["montant_paye"], donnees["reference_transaction"])
            except ErreurMetier as erreur:
                messages.error(requete, str(erreur))
            else:
                panier.vider()
                messages.success(requete, f"Vente {vente.numero} enregistrée.")
                return redirect("ventes:detail", pk=vente.pk)
    else:
        formulaire = ValidationVenteForm(
            total=total, initial={"cle_unicite": uuid.uuid4(),
                                  "montant_paye": total})
    return render(requete, "ventes/validation.html", {
        "formulaire": formulaire, "lignes": lignes, "total": total})


                                                                           
@acces("ventes.view_vente")
def historique(requete):
    ventes = Vente.objects.select_related("utilisateur", "client")
    filtre = FiltreVentesForm(requete.GET)
    if filtre.is_valid():
        donnees = filtre.cleaned_data
        if donnees["q"]:
            ventes = ventes.filter(Q(numero__icontains=donnees["q"])
                                   | Q(client__nom__icontains=donnees["q"]))
        if donnees["statut"]:
            ventes = ventes.filter(statut=donnees["statut"])
        if donnees["date_debut"]:
            ventes = ventes.filter(date_vente__date__gte=donnees["date_debut"])
        if donnees["date_fin"]:
            ventes = ventes.filter(date_vente__date__lte=donnees["date_fin"])
    page, parametres_get = paginer(requete, ventes, par_page=10)
    return render(requete, "ventes/historique.html", {
        "filtre": filtre, "page": page, "parametres_get": parametres_get})


@acces("ventes.view_vente")
def detail_vente(requete, pk):
    vente = get_object_or_404(
        Vente.objects.select_related("utilisateur", "client"), pk=pk)
    return render(requete, "ventes/detail.html", {
        "vente": vente,
        "lignes": vente.lignes.select_related("medicament", "lot"),
        "paiements": vente.paiements.select_related("utilisateur", "confirme_par"),
        "retours": vente.retours.all(),
    })


@acces("ventes.view_vente")
def recu_vente(requete, pk):
    vente = get_object_or_404(Vente, pk=pk)
    return render(requete, "ventes/recu.html", {
        "vente": vente, "recu": services.donnees_recu(vente)})


                                                                           
@acces("ventes.add_paiement")
def ajouter_paiement(requete, pk):
    vente = get_object_or_404(Vente, pk=pk)
    formulaire = PaiementForm(requete.POST or None)
    if requete.method == "POST" and formulaire.is_valid():
        donnees = formulaire.cleaned_data
        try:
            services.creer_paiement(vente, donnees["mode"], donnees["montant"],
                                    requete.user, donnees["reference_transaction"])
        except ErreurMetier as erreur:
            messages.error(requete, str(erreur))
        else:
            messages.success(requete, "Paiement enregistré.")
            return redirect("ventes:detail", pk=vente.pk)
    return render(requete, "ventes/paiement_form.html", {
        "formulaire": formulaire, "vente": vente})


@acces("ventes.change_paiement")
@require_POST
def confirmer_paiement(requete, pk):
    paiement = get_object_or_404(Paiement, pk=pk)
    try:
        services.confirmer_paiement(paiement, requete.user)
        messages.success(requete, "Paiement confirmé.")
    except ErreurMetier as erreur:
        messages.error(requete, str(erreur))
    return redirect("ventes:detail", pk=paiement.vente_id)


@acces("ventes.change_paiement")
@require_POST
def refuser_paiement(requete, pk):
    paiement = get_object_or_404(Paiement, pk=pk)
    try:
        services.refuser_paiement(paiement, requete.user)
        messages.warning(requete, "Paiement marqué comme échoué.")
    except ErreurMetier as erreur:
        messages.error(requete, str(erreur))
    return redirect("ventes:detail", pk=paiement.vente_id)


                                                                          
@acces("ventes.add_retourvente")
def retour_vente(requete, pk):
    vente = get_object_or_404(Vente, pk=pk)
    if vente.statut == Vente.RETOURNEE:
        messages.error(requete, "Cette vente est déjà entièrement retournée.")
        return redirect("ventes:detail", pk=vente.pk)
    formulaire = RetourVenteForm(requete.POST or None, vente=vente)
    if requete.method == "POST" and formulaire.is_valid():
        donnees = formulaire.cleaned_data
        try:
            retour = services.enregistrer_retour_vente(
                vente, requete.user, formulaire.lignes_demandees(),
                donnees["motif"], donnees["mode_remboursement"],
                donnees["montant_rembourse"])
        except ErreurMetier as erreur:
            messages.error(requete, str(erreur))
        else:
            messages.success(requete, f"Retour {retour.numero} enregistré.")
            return redirect("ventes:detail_retour", pk=retour.pk)
    return render(requete, "ventes/retour_form.html", {
        "formulaire": formulaire, "vente": vente})


@acces("ventes.annuler_vente")
def annuler_vente(requete, pk):
    vente = get_object_or_404(Vente, pk=pk)
    formulaire = AnnulationForm(requete.POST or None)
    if requete.method == "POST" and formulaire.is_valid():
        donnees = formulaire.cleaned_data
        try:
            retour = services.annuler_vente(vente, requete.user, donnees["motif"],
                                            donnees["mode_remboursement"])
        except ErreurMetier as erreur:
            messages.error(requete, str(erreur))
        else:
            messages.success(requete, f"Vente {vente.numero} annulée ({retour.numero}).")
            return redirect("ventes:detail", pk=vente.pk)
    return render(requete, "ventes/annulation_form.html", {
        "formulaire": formulaire, "vente": vente})


@acces("ventes.view_retourvente")
def liste_retours(requete):
    retours = RetourVente.objects.select_related("vente", "utilisateur")
    page, parametres_get = paginer(requete, retours, par_page=10)
    return render(requete, "ventes/liste_retours.html", {
        "page": page, "parametres_get": parametres_get})


@acces("ventes.view_retourvente")
def detail_retour(requete, pk):
    retour = get_object_or_404(
        RetourVente.objects.select_related("vente", "utilisateur"), pk=pk)
    return render(requete, "ventes/detail_retour.html", {
        "retour": retour,
        "lignes": retour.lignes.select_related("ligne_vente__medicament",
                                               "ligne_vente__lot")})