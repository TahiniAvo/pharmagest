from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from coeur.exceptions import ErreurMetier
from coeur.models import enregistrer_audit
from . import services
from .forms import AjustementForm
from .models import LotStock, MouvementStock
from .outils import acces, paginer


@acces("stock.view_lotstock")
def liste_lots(requete):
    aujourdhui = timezone.localdate()
    lots = LotStock.objects.select_related("medicament").order_by("date_peremption", "id")
    q = requete.GET.get("q", "").strip()
    etat = requete.GET.get("etat", "en_stock")
    if q:
        lots = lots.filter(
            Q(medicament__nom_commercial__icontains=q) | Q(numero_lot__icontains=q))
    if etat == "en_stock":
        lots = lots.filter(quantite_restante__gt=0)
    elif etat == "perime":
        lots = lots.filter(quantite_restante__gt=0, date_peremption__lt=aujourdhui)
    elif etat == "bloque":
        lots = lots.filter(bloque=True)
    elif etat == "epuise":
        lots = lots.filter(quantite_restante=0)
    page, parametres = paginer(requete, lots)
    for lot in page.object_list:
        lot.etat_libelle, lot.etat_classe = services.etat_lot(lot)
    return render(requete, "stock/lots.html",
                  {"page": page, "parametres": parametres, "q": q, "etat": etat})


@acces("stock.view_lotstock")
def alertes(requete):
    try:
        jours = int(requete.GET.get("jours", 90))
    except ValueError:
        jours = 90
    if jours not in (30, 60, 90):
        jours = 90
    contexte = {
        "jours": jours,
        "ruptures": services.medicaments_en_rupture(),
        "stocks_faibles": services.medicaments_stock_faible(),
        "proches": services.lots_peremption_proche(jours),
        "perimes": services.lots_perimes(),
    }
    return render(requete, "stock/alertes.html", contexte)


@acces("stock.view_mouvementstock")
def liste_mouvements(requete):
    mouvements = MouvementStock.objects.select_related(
        "lot", "lot__medicament", "utilisateur").order_by("-id")
    q = requete.GET.get("q", "").strip()
    type_mouvement = requete.GET.get("type", "")
    if q:
        mouvements = mouvements.filter(
            Q(lot__medicament__nom_commercial__icontains=q)
            | Q(lot__numero_lot__icontains=q)
            | Q(reference__icontains=q))
    if type_mouvement:
        mouvements = mouvements.filter(type_mouvement=type_mouvement)
    page, parametres = paginer(requete, mouvements, 20)
    types = [(services.TYPE_ENTREE_ACHAT, "Entrée (achat)"),
             (services.TYPE_SORTIE_VENTE, "Sortie (vente)"),
             (services.TYPE_RETOUR_VENTE, "Retour de vente"),
             (services.TYPE_CORRECTION, "Correction d'inventaire")]
    return render(requete, "stock/mouvements.html", {
        "page": page, "parametres": parametres, "q": q,
        "type": type_mouvement, "types": types})


@acces("stock.corriger_stock")
def ajuster_lot(requete, pk):
    lot = get_object_or_404(LotStock.objects.select_related("medicament"), pk=pk)
    if requete.method == "POST":
        formulaire = AjustementForm(requete.POST)
        if formulaire.is_valid():
            try:
                ecart = services.corriger_stock(
                    lot, formulaire.cleaned_data["quantite_comptee"],
                    requete.user, formulaire.cleaned_data["motif"])
            except ErreurMetier as erreur:
                messages.error(requete, str(erreur))
            else:
                enregistrer_audit(requete.user, "Correction d'inventaire",
                                  f"Lot {lot.numero_lot} ({lot.medicament}) : écart de {ecart}")
                messages.success(requete, f"Stock corrigé (écart : {ecart}).")
                return redirect("stock:lots")
    else:
        formulaire = AjustementForm(initial={"quantite_comptee": lot.quantite_restante})
    return render(requete, "stock/ajustement.html", {"lot": lot, "form": formulaire})


@acces("stock.bloquer_lot")
@require_POST
def basculer_blocage_lot(requete, pk):
    lot = get_object_or_404(LotStock, pk=pk)
    lot.bloque = not lot.bloque
    lot.save(update_fields=["bloque"])
    action = "bloqué" if lot.bloque else "débloqué"
    enregistrer_audit(requete.user, "Blocage de lot", f"Lot {lot.numero_lot} {action}")
    messages.success(requete, f"Le lot {lot.numero_lot} a été {action}.")
    return redirect("stock:lots")