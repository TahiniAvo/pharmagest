from datetime import timedelta

from django.db import transaction
from django.db.models import F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from coeur.exceptions import ErreurMetier
from medicaments.models import Medicament
from .models import LotStock, MouvementStock

                                                                
TYPE_ENTREE_ACHAT = "entree_achat"
TYPE_SORTIE_VENTE = "sortie_vente"
TYPE_RETOUR_VENTE = "retour_vente"
TYPE_CORRECTION = "correction"

DELAI_ALERTE_PEREMPTION = 90         


                                                                               

def lots_delivrables(medicament):
    aujourdhui = timezone.localdate()
    return LotStock.objects.filter(
        medicament=medicament, bloque=False, quantite_restante__gt=0,
        date_peremption__gte=aujourdhui,
    ).order_by("date_peremption", "id")


def stock_disponible(medicament):
    total = lots_delivrables(medicament).aggregate(total=Sum("quantite_restante"))["total"]
    return total or 0


def allouer_fefo(medicament, quantite):
    if quantite <= 0:
        raise ErreurMetier("La quantité doit être strictement positive.")
    if quantite > stock_disponible(medicament):
        raise ErreurMetier(f"Stock insuffisant pour « {medicament} ».")
    reste = quantite
    repartition = []
    for lot in lots_delivrables(medicament):
        prise = min(lot.quantite_restante, reste)
        repartition.append((lot, prise))
        reste -= prise
        if reste == 0:
            break
    return repartition


def etat_lot(lot):
    aujourdhui = timezone.localdate()
    if lot.quantite_restante == 0:
        return "Épuisé", "secondary"
    if lot.bloque:
        return "Bloqué", "dark"
    if lot.date_peremption < aujourdhui:
        return "Périmé", "danger"
    if lot.date_peremption <= aujourdhui + timedelta(days=DELAI_ALERTE_PEREMPTION):
        return "Péremption proche", "warning"
    return "Valide", "success"


def medicaments_avec_stock():
    aujourdhui = timezone.localdate()
    vendable = Q(lots__bloque=False, lots__date_peremption__gte=aujourdhui)
    return Medicament.objects.annotate(
        stock_calcule=Coalesce(Sum("lots__quantite_restante", filter=vendable), Value(0))
    )


def medicaments_en_rupture():
    return medicaments_avec_stock().filter(actif=True, stock_calcule=0)


def medicaments_stock_faible():
    return medicaments_avec_stock().filter(
        actif=True, stock_calcule__gt=0, stock_calcule__lte=F("seuil_alerte"))


def lots_peremption_proche(jours=DELAI_ALERTE_PEREMPTION):
    aujourdhui = timezone.localdate()
    return LotStock.objects.filter(
        quantite_restante__gt=0, date_peremption__gte=aujourdhui,
        date_peremption__lte=aujourdhui + timedelta(days=jours),
    ).select_related("medicament").order_by("date_peremption")


def lots_perimes():
    return LotStock.objects.filter(
        quantite_restante__gt=0, date_peremption__lt=timezone.localdate()
    ).select_related("medicament").order_by("date_peremption")


                                                                                

def recevoir_lot(medicament, numero_lot, date_peremption, quantite, utilisateur, reference=""):
    numero_lot = (numero_lot or "").strip()
    if quantite <= 0:
        raise ErreurMetier("La quantité reçue doit être strictement positive.")
    if not numero_lot:
        raise ErreurMetier("Le numéro de lot est obligatoire.")
    if date_peremption is None:
        raise ErreurMetier("La date de péremption est obligatoire.")
    if date_peremption <= timezone.localdate():
        raise ErreurMetier(f"Le lot {numero_lot} est déjà périmé : réception refusée.")

    with transaction.atomic():
        lot = LotStock.objects.select_for_update().filter(
            medicament=medicament, numero_lot=numero_lot).first()
        if lot is None:
            lot = LotStock.objects.create(
                medicament=medicament, numero_lot=numero_lot,
                date_peremption=date_peremption,
                quantite_recue=quantite, quantite_restante=quantite)
        else:
            if lot.date_peremption != date_peremption:
                raise ErreurMetier(
                    f"Le lot {numero_lot} existe déjà avec une autre date de péremption.")
            LotStock.objects.filter(pk=lot.pk).update(
                quantite_restante=F("quantite_restante") + quantite,
                quantite_recue=F("quantite_recue") + quantite)
            lot.refresh_from_db()
        MouvementStock.objects.create(
            lot=lot, type_mouvement=TYPE_ENTREE_ACHAT, quantite=quantite,
            quantite_lot_apres=lot.quantite_restante,
            reference=reference, utilisateur=utilisateur)
    return lot


def enregistrer_sortie(lot, quantite, utilisateur, reference="", motif="",
                       type_mouvement=TYPE_SORTIE_VENTE):
    if quantite <= 0:
        raise ErreurMetier("La quantité doit être strictement positive.")
    with transaction.atomic():
        lot = LotStock.objects.select_for_update().get(pk=lot.pk)
        if lot.bloque:
            raise ErreurMetier(f"Le lot {lot.numero_lot} est bloqué.")
        if lot.date_peremption < timezone.localdate():
            raise ErreurMetier(f"Le lot {lot.numero_lot} est périmé.")
                                                                               
        modifies = LotStock.objects.filter(
            pk=lot.pk, quantite_restante__gte=quantite
        ).update(quantite_restante=F("quantite_restante") - quantite)
        if modifies == 0:
            raise ErreurMetier(f"Stock insuffisant dans le lot {lot.numero_lot}.")
        lot.refresh_from_db(fields=["quantite_restante"])
        MouvementStock.objects.create(
            lot=lot, type_mouvement=type_mouvement, quantite=-quantite,
            quantite_lot_apres=lot.quantite_restante,
            reference=reference, motif=motif, utilisateur=utilisateur)
    return lot


def enregistrer_retour(lot, quantite, utilisateur, reference="", motif=""):
    if quantite <= 0:
        raise ErreurMetier("La quantité doit être strictement positive.")
    with transaction.atomic():
        lot = LotStock.objects.select_for_update().get(pk=lot.pk)
        LotStock.objects.filter(pk=lot.pk).update(
            quantite_restante=F("quantite_restante") + quantite)
        lot.refresh_from_db(fields=["quantite_restante"])
        MouvementStock.objects.create(
            lot=lot, type_mouvement=TYPE_RETOUR_VENTE, quantite=quantite,
            quantite_lot_apres=lot.quantite_restante,
            reference=reference, motif=motif, utilisateur=utilisateur)
    return lot


def corriger_stock(lot, nouvelle_quantite, utilisateur, motif):
    if nouvelle_quantite < 0:
        raise ErreurMetier("La quantité comptée ne peut pas être négative.")
    if not motif or not motif.strip():
        raise ErreurMetier("Le motif de la correction est obligatoire.")
    with transaction.atomic():
        lot = LotStock.objects.select_for_update().get(pk=lot.pk)
        ecart = nouvelle_quantite - lot.quantite_restante
        if ecart == 0:
            raise ErreurMetier("La quantité comptée est identique au stock enregistré.")
        LotStock.objects.filter(pk=lot.pk).update(quantite_restante=nouvelle_quantite)
        MouvementStock.objects.create(
            lot=lot, type_mouvement=TYPE_CORRECTION, quantite=ecart,
            quantite_lot_apres=nouvelle_quantite,
            reference="Inventaire", motif=motif.strip(), utilisateur=utilisateur)
    return ecart