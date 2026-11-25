from decimal import Decimal

from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from coeur.exceptions import ErreurMetier
from stock import services as services_stock
from .models import CommandeAchat, LigneAchat, LigneReception, ReceptionAchat

                                                                     
BROUILLON = "brouillon"
COMMANDEE = "commandee"
PARTIELLE = "partielle"
RECUE = "recue"
ANNULEE = "annulee"

_DECIMAL = DecimalField(max_digits=14, decimal_places=2)
_ZERO = Value(Decimal("0.00"), output_field=_DECIMAL)


def commandes_avec_total():
    montant_commande = ExpressionWrapper(
        F("lignes__quantite_commandee") * F("lignes__prix_achat_unitaire"),
        output_field=_DECIMAL)
    montant_recu = ExpressionWrapper(
        F("lignes__quantite_recue") * F("lignes__prix_achat_unitaire"),
        output_field=_DECIMAL)
    return CommandeAchat.objects.annotate(
        total_calcule=Coalesce(Sum(montant_commande), _ZERO),
        recu_calcule=Coalesce(Sum(montant_recu), _ZERO))


def valider_commande(commande, utilisateur):
    instance_appelante = commande
    with transaction.atomic():
        commande = CommandeAchat.objects.select_for_update().get(pk=commande.pk)
        if commande.statut != BROUILLON:
            raise ErreurMetier("Seule une commande en brouillon peut être validée.")
        if not LigneAchat.objects.filter(commande=commande).exists():
            raise ErreurMetier("La commande ne contient aucune ligne.")
        commande.statut = COMMANDEE
        commande.date_commande = timezone.now()
        commande.valide_par = utilisateur
        commande.save(update_fields=["statut", "date_commande", "valide_par"])
        instance_appelante.statut = commande.statut
        instance_appelante.date_commande = commande.date_commande
        instance_appelante.valide_par = commande.valide_par
    return commande


def annuler_commande(commande, utilisateur):
    if commande.statut not in (BROUILLON, COMMANDEE):
        raise ErreurMetier("Cette commande ne peut plus être annulée.")
    if ReceptionAchat.objects.filter(commande=commande).exists():
        raise ErreurMetier("Une réception existe déjà pour cette commande.")
    commande.statut = ANNULEE
    commande.save(update_fields=["statut"])


def enregistrer_reception(commande, lignes_saisies, utilisateur, note=""):
    lignes_saisies = [ligne for ligne in lignes_saisies if ligne["quantite"] > 0]
    if not lignes_saisies:
        raise ErreurMetier("Saisissez au moins une quantité reçue.")

    with transaction.atomic():
        commande = CommandeAchat.objects.select_for_update().get(pk=commande.pk)
        if commande.statut not in (COMMANDEE, PARTIELLE):
            raise ErreurMetier("Cette commande n'est pas en attente de réception.")

        reception = ReceptionAchat.objects.create(
            commande=commande, recu_par=utilisateur, note=note)

        for saisie in lignes_saisies:
            ligne_achat = LigneAchat.objects.select_for_update().select_related(
                "medicament").filter(pk=saisie["ligne_achat"].pk, commande=commande).first()
            if ligne_achat is None:
                raise ErreurMetier("Ligne de commande invalide.")
            reste = ligne_achat.quantite_commandee - ligne_achat.quantite_recue
            if saisie["quantite"] > reste:
                raise ErreurMetier(
                    f"« {ligne_achat.medicament} » : quantité reçue supérieure "
                    f"au reste à recevoir ({reste}).")
                                                                         
            lot = services_stock.recevoir_lot(
                ligne_achat.medicament, saisie["numero_lot"], saisie["date_peremption"],
                saisie["quantite"], utilisateur, reference=reception.numero)
            LigneReception.objects.create(
                reception=reception, ligne_achat=ligne_achat,
                quantite_recue=saisie["quantite"], lot=lot)
            LigneAchat.objects.filter(pk=ligne_achat.pk).update(
                quantite_recue=F("quantite_recue") + saisie["quantite"])

        tout_recu = not LigneAchat.objects.filter(
            commande=commande, quantite_recue__lt=F("quantite_commandee")).exists()
        commande.statut = RECUE if tout_recu else PARTIELLE
        commande.save(update_fields=["statut"])
    return reception