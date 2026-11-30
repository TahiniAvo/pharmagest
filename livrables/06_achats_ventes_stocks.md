# 6. Achats, ventes et stock

## Achats

Dans achats/services.py, une commande peut être brouillon, commandée, partiellement réceptionnée, entièrement réceptionnée ou annulée.

La création de la commande ne change pas le stock. Le stock augmente seulement quand une réception est enregistrée.

## Stock

Dans stock/services.py, chaque entrée ou sortie crée un mouvement. Le stock ne peut pas devenir négatif.

Les lots périmés ou bloqués ne peuvent pas être vendus. Les ventes utilisent le FEFO, c'est-à-dire que le lot dont la date de péremption arrive en premier est utilisé.

## Ventes

Dans ventes/services.py, la vente et la sortie de stock sont faites dans une même transaction. Une même clé de vente empêche la double validation.

Le prix utilisé à la vente est enregistré dans la ligne de vente. Les retours conservent la vente d'origine et peuvent remettre les produits dans le stock.

## Fichier `achats/services.py`

```python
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
```

## Fichier `stock/services.py`

```python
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
```

## Fichier `ventes/services.py`

```python
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, F, Q, Sum
from django.utils import timezone

from coeur.audit import enregistrer_audit                                      
from coeur.exceptions import ErreurMetier
from medicaments.models import Medicament
from stock import services as services_stock
from stock.models import LotStock

from .models import (CENTIMES, ZERO, LigneRetour, LigneVente, Paiement,
                     RetourVente, Vente, somme)


def _tracer(utilisateur, action, objet):
    enregistrer_audit(utilisateur, action, str(objet))


def _en_decimal(valeur, nom_champ="montant"):
    try:
        return Decimal(str(valeur)).quantize(CENTIMES)
    except (InvalidOperation, TypeError, ValueError):
        raise ErreurMetier(f"Le champ « {nom_champ} » est invalide.")


                                                                       
              
                                                                       
def chercher_medicaments(texte):
    resultats = (services_stock.medicaments_avec_stock()
             .filter(actif=True)
             .filter(Q(nom_commercial__icontains=texte)
                 | Q(code_barres__icontains=texte))
             .order_by("nom_commercial")[:20])
    medicaments = list(resultats)
    for medicament in medicaments:
        medicament.lots_disponibles = list(
            services_stock.lots_delivrables(medicament))
    return medicaments


def medicament_par_code_barres(code):
    return Medicament.objects.filter(code_barres=code, actif=True).first()


                                                                       
                                                     
                                                                       
class Panier:

    CLE_SESSION = "panier_caisse"

    def __init__(self, requete):
        self.session = requete.session
        self.articles = self.session.get(self.CLE_SESSION, [])

    def _enregistrer(self):
        self.session[self.CLE_SESSION] = self.articles
        self.session.modified = True

    def _verifier(self, medicament, lot, quantite, index_ignore=None):
        if quantite <= 0:
            raise ErreurMetier("La quantité doit être strictement positive.")
        if not medicament.actif:
            raise ErreurMetier(f"« {medicament.nom_commercial} » est archivé : vente impossible.")

        autres = [a for i, a in enumerate(self.articles) if i != index_ignore]
        deja = sum(a["quantite"] for a in autres
                   if a["medicament_id"] == medicament.pk)
        disponible = services_stock.stock_disponible(medicament)
        if deja + quantite > disponible:
            raise ErreurMetier(
                f"Stock insuffisant pour « {medicament.nom_commercial} » : "
                f"{disponible} unité(s) disponible(s).")

        if lot is not None:
            if lot.medicament_id != medicament.pk:
                raise ErreurMetier("Ce lot n'appartient pas à ce médicament.")
            vendable = services_stock.lots_delivrables(medicament).filter(pk=lot.pk)
            if not vendable.exists():
                raise ErreurMetier(
                    f"Le lot {lot.numero_lot} n'est pas vendable "
                    "(périmé, bloqué ou épuisé).")
            premier_lot = services_stock.lots_delivrables(medicament).first()
            if premier_lot is None or premier_lot.pk != lot.pk:
                raise ErreurMetier(
                    "Respectez le FEFO : utilisez le lot dont la péremption arrive en premier.")
            deja_lot = sum(a["quantite"] for a in autres
                           if a["lot_id"] == lot.pk)
            if deja_lot + quantite > lot.quantite_restante:
                raise ErreurMetier(
                    f"Le lot {lot.numero_lot} ne contient que "
                    f"{lot.quantite_restante} unité(s).")

    def ajouter(self, medicament, quantite, lot=None):
        lot_id = lot.pk if lot else None
        index = None
        for i, article in enumerate(self.articles):
            if article["medicament_id"] == medicament.pk and article["lot_id"] == lot_id:
                index = i
        nouvelle_quantite = quantite
        if index is not None:
            nouvelle_quantite += self.articles[index]["quantite"]
        self._verifier(medicament, lot, nouvelle_quantite, index_ignore=index)
        if index is None:
            self.articles.append({"medicament_id": medicament.pk,
                                  "lot_id": lot_id,
                                  "quantite": nouvelle_quantite})
        else:
            self.articles[index]["quantite"] = nouvelle_quantite
        self._enregistrer()

    def modifier(self, index, quantite):
        if not 0 <= index < len(self.articles):
            raise ErreurMetier("Ligne de panier introuvable.")
        article = self.articles[index]
        medicament = Medicament.objects.get(pk=article["medicament_id"])
        lot = LotStock.objects.get(pk=article["lot_id"]) if article["lot_id"] else None
        self._verifier(medicament, lot, quantite, index_ignore=index)
        article["quantite"] = quantite
        self._enregistrer()

    def retirer(self, index):
        if not 0 <= index < len(self.articles):
            raise ErreurMetier("Ligne de panier introuvable.")
        del self.articles[index]
        self._enregistrer()

    def vider(self):
        self.articles = []
        self._enregistrer()

    def est_vide(self):
        return len(self.articles) == 0

    def lignes(self):
        medicaments = Medicament.objects.in_bulk(
            [a["medicament_id"] for a in self.articles])
        lots = LotStock.objects.in_bulk(
            [a["lot_id"] for a in self.articles if a["lot_id"]])
        resultat = []
        for index, article in enumerate(self.articles):
            medicament = medicaments.get(article["medicament_id"])
            if medicament is None:
                continue
            prix = medicament.prix_vente
            resultat.append({
                "index": index,
                "medicament": medicament,
                "lot": lots.get(article["lot_id"]),
                "quantite": article["quantite"],
                "prix_unitaire": prix,
                "sous_total": (prix * article["quantite"]).quantize(CENTIMES),
            })
        return resultat

    def total(self):
        return sum((ligne["sous_total"] for ligne in self.lignes()), ZERO)


                                                                       
                           
                                                                       
def _vendre_ligne(vente, medicament, lot, quantite, utilisateur):
                                                                              
    medicament = Medicament.objects.get(pk=medicament.pk)
    if not medicament.actif:
        raise ErreurMetier(f"« {medicament.nom_commercial} » est archivé : vente impossible.")
    if quantite <= 0:
        raise ErreurMetier("La quantité doit être strictement positive.")

    if lot is not None:
        if lot.medicament_id != medicament.pk:
            raise ErreurMetier("Ce lot n'appartient pas à ce médicament.")
        lot = LotStock.objects.select_for_update().select_related("medicament").get(pk=lot.pk)
        premier_lot = services_stock.lots_delivrables(medicament).first()
        if premier_lot is None or premier_lot.pk != lot.pk:
            raise ErreurMetier(
                "Respectez le FEFO : utilisez le lot dont la péremption arrive en premier.")
        repartition = services_stock.allouer_fefo(medicament, quantite)
    else:
                                                                                
        repartition = services_stock.allouer_fefo(medicament, quantite)

    total_ligne = ZERO
    for lot_alloue, qte in repartition:
                                                                        
        services_stock.enregistrer_sortie(
            lot_alloue, qte, utilisateur, reference=f"Vente {vente.numero}")
        ligne = LigneVente.objects.create(
            vente=vente, medicament=medicament, lot=lot_alloue,
            quantite=qte, prix_unitaire=medicament.prix_vente)
        total_ligne += ligne.sous_total
    return total_ligne


def valider_vente(articles, utilisateur, cle_unicite, client=None,
                  mode=Paiement.ESPECES, montant=None, reference=""):
    if not articles:
        raise ErreurMetier("Le panier est vide.")
    if Vente.objects.filter(cle_unicite=cle_unicite).exists():
        raise ErreurMetier("Cette vente a déjà été validée.")
    montant = _en_decimal(montant, "montant payé")

    try:
        with transaction.atomic():
            vente = Vente.objects.create(utilisateur=utilisateur, client=client,
                                         cle_unicite=cle_unicite)
                                                                
            ordonnees = sorted(articles, key=lambda a: a[1] is None)
            total = ZERO
            for medicament, lot, quantite in ordonnees:
                total += _vendre_ligne(vente, medicament, lot, quantite,
                                       utilisateur)
            vente.total = total.quantize(CENTIMES)
            vente.save(update_fields=["total"])

            if montant < vente.total and client is None:
                raise ErreurMetier(
                    "Un client identifié est obligatoire pour un paiement partiel.")
            creer_paiement(vente, mode, montant, utilisateur, reference)
            _tracer(utilisateur, "Vente validée", f"{vente.numero} - {vente.total}")
    except IntegrityError:
                                                                              
        raise ErreurMetier("Cette vente a déjà été validée.")
    return vente


                                                                       
              
                                                                       
def creer_paiement(vente, mode, montant, utilisateur, reference=""):
    montant = _en_decimal(montant)
    reference = (reference or "").strip()
    if mode not in [code for code, _ in Paiement.MODES]:
        raise ErreurMetier("Mode de paiement inconnu.")
    if montant <= 0:
        raise ErreurMetier("Le montant du paiement doit être strictement positif.")

    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        if montant > vente.reste_a_payer:
            raise ErreurMetier(
                f"Le montant dépasse le reste à payer ({vente.reste_a_payer}).")

        if mode in Paiement.MODES_A_VERIFIER:
            if not reference:
                raise ErreurMetier(
                    "La référence de la transaction est obligatoire "
                    "pour ce mode de paiement.")
            doublon = (Paiement.objects
                       .filter(mode=mode, reference_transaction=reference)
                       .exclude(statut=Paiement.ECHOUE).exists())
            if doublon:
                raise ErreurMetier("Cette référence de transaction a déjà été utilisée.")
            statut = Paiement.EN_ATTENTE
        else:
            statut = Paiement.CONFIRME

        paiement = Paiement.objects.create(
            vente=vente, mode=mode, montant=montant, statut=statut,
            reference_transaction=reference, utilisateur=utilisateur)
        if statut == Paiement.CONFIRME:
            paiement.confirme_par = utilisateur
            paiement.date_confirmation = timezone.now()
            paiement.save(update_fields=["confirme_par", "date_confirmation"])
        _tracer(utilisateur, "Paiement enregistré",
                f"{vente.numero} - {paiement}")
    return paiement


def confirmer_paiement(paiement, utilisateur):
    with transaction.atomic():
        paiement = Paiement.objects.select_for_update().get(pk=paiement.pk)
        if paiement.statut != Paiement.EN_ATTENTE:
            raise ErreurMetier("Ce paiement n'est plus en attente.")
        paiement.statut = Paiement.CONFIRME
        paiement.confirme_par = utilisateur
        paiement.date_confirmation = timezone.now()
        paiement.save(update_fields=["statut", "confirme_par", "date_confirmation"])
        _tracer(utilisateur, "Paiement confirmé", paiement)
    return paiement


def refuser_paiement(paiement, utilisateur):
    with transaction.atomic():
        paiement = Paiement.objects.select_for_update().get(pk=paiement.pk)
        if paiement.statut != Paiement.EN_ATTENTE:
            raise ErreurMetier("Ce paiement n'est plus en attente.")
        paiement.statut = Paiement.ECHOUE
        paiement.save(update_fields=["statut"])
        _tracer(utilisateur, "Paiement refusé", paiement)
    return paiement


                                                                       
                           
                                                                       
def _lot_remettable(lot):
    lot = LotStock.objects.get(pk=lot.pk)
    return (not lot.bloque) and lot.date_peremption >= timezone.localdate()


def enregistrer_retour_vente(vente, utilisateur, lignes_retour, motif,
                             mode_remboursement="aucun", montant_rembourse=None,
                             type_retour=RetourVente.TYPE_RETOUR):
    lignes_retour = [ligne for ligne in lignes_retour if ligne[1] > 0]
    if not lignes_retour:
        raise ErreurMetier("Aucune quantité à retourner.")
    if not (motif or "").strip():
        raise ErreurMetier("Le motif du retour est obligatoire.")

    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        if vente.statut == Vente.RETOURNEE:
            raise ErreurMetier("Cette vente est déjà entièrement retournée.")

        retour = RetourVente.objects.create(
            vente=vente, utilisateur=utilisateur, motif=motif.strip(),
            type_retour=type_retour)

        valeur_retour = ZERO
        for ligne, quantite, remettre in lignes_retour:
            ligne = LigneVente.objects.select_related("lot", "medicament").get(pk=ligne.pk)
            if ligne.vente_id != vente.pk:
                raise ErreurMetier("Cette ligne n'appartient pas à la vente.")
            if quantite > ligne.quantite_restante:
                raise ErreurMetier(
                    f"« {ligne.medicament.nom_commercial} » (lot {ligne.lot.numero_lot}) : "
                    f"il ne reste que {ligne.quantite_restante} unité(s) retournable(s).")
            if remettre:
                if not _lot_remettable(ligne.lot):
                    raise ErreurMetier(
                        f"Le lot {ligne.lot.numero_lot} est périmé ou bloqué : "
                        "la remise en stock est interdite.")
                services_stock.enregistrer_retour(
                    ligne.lot, quantite, utilisateur,
                    reference=f"Retour {retour.numero}", motif=motif.strip())
            ligne_retour = LigneRetour.objects.create(
                retour=retour, ligne_vente=ligne, quantite=quantite,
                prix_unitaire=ligne.prix_unitaire, remis_en_stock=remettre)
            valeur_retour += ligne_retour.sous_total

                                                             
        maximum = max(vente.paye_net - (vente.total_net - valeur_retour), ZERO)
        if montant_rembourse is None:
            montant = maximum if mode_remboursement != "aucun" else ZERO
        else:
            montant = _en_decimal(montant_rembourse, "montant remboursé")
        if montant < 0:
            raise ErreurMetier("Le montant remboursé ne peut pas être négatif.")
        if montant > maximum:
            raise ErreurMetier(
                f"Remboursement trop élevé : maximum autorisé {maximum}.")
        if montant > 0 and mode_remboursement == "aucun":
            raise ErreurMetier("Choisissez un mode de remboursement.")
        if montant == 0:
            mode_remboursement = "aucun"

        retour.montant_total = valeur_retour.quantize(CENTIMES)
        retour.mode_remboursement = mode_remboursement
        retour.montant_rembourse = montant
        retour.save(update_fields=["montant_total", "mode_remboursement",
                                   "montant_rembourse"])

        toutes_retournees = all(l.quantite_restante == 0 for l in vente.lignes.all())
        vente.statut = (Vente.RETOURNEE if toutes_retournees
                        else Vente.PARTIELLEMENT_RETOURNEE)
        vente.save(update_fields=["statut"])
        _tracer(utilisateur, "Retour de vente",
                f"{retour.numero} sur {vente.numero} - remboursé {montant}")
    return retour


def annuler_vente(vente, utilisateur, motif, mode_remboursement="aucun"):
    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        lignes = [(ligne, ligne.quantite_restante, _lot_remettable(ligne.lot))
                  for ligne in vente.lignes.select_related("lot")
                  if ligne.quantite_restante > 0]
        return enregistrer_retour_vente(
            vente, utilisateur, lignes, motif, mode_remboursement,
            type_retour=RetourVente.TYPE_ANNULATION)


                                                                       
                                                 
                                                                       
def _nom_utilisateur(utilisateur):
    return utilisateur.get_full_name() or utilisateur.get_username()


def donnees_recu(vente):
    pharmacie = getattr(settings, "PHARMACIE", {
        "nom": "PharmaGest", "adresse": "", "telephone": "", "nif": ""})
    lignes = [{
        "designation": ligne.medicament.nom_commercial,
        "dosage": ligne.medicament.dosage,
        "numero_lot": ligne.lot.numero_lot,
        "date_peremption": ligne.lot.date_peremption,
        "quantite": ligne.quantite,
        "prix_unitaire": ligne.prix_unitaire,
        "sous_total": ligne.sous_total,
    } for ligne in vente.lignes.select_related("medicament", "lot")]
    paiements = [{
        "mode": p.get_mode_display(), "montant": p.montant,
        "statut": p.get_statut_display(),
        "reference": p.reference_transaction, "date": p.date_paiement,
    } for p in vente.paiements.all()]
    retours = [{
        "numero": r.numero, "date": r.date_retour,
        "montant_total": r.montant_total,
        "montant_rembourse": r.montant_rembourse,
        "mode_remboursement": r.get_mode_remboursement_display(),
    } for r in vente.retours.all()]
    return {
        "pharmacie": pharmacie,
        "numero": vente.numero,
        "date": timezone.localtime(vente.date_vente),
        "caissier": _nom_utilisateur(vente.utilisateur),
        "client": vente.client.nom if vente.client else "Client comptoir",
        "statut": vente.get_statut_display(),
        "lignes": lignes,
        "total": vente.total,
        "total_retourne": vente.total_retourne,
        "total_net": vente.total_net,
        "paiements": paiements,
        "total_paye": vente.total_paye,
        "reste_a_payer": vente.reste_a_payer,
        "statut_paiement": vente.statut_paiement[0],
        "retours": retours,
    }


def donnees_recu_retour(retour):
    return {
        "pharmacie": getattr(settings, "PHARMACIE", {"nom": "PharmaGest"}),
        "numero": retour.numero,
        "vente_numero": retour.vente.numero,
        "date": timezone.localtime(retour.date_retour),
        "type": retour.get_type_retour_display(),
        "responsable": _nom_utilisateur(retour.utilisateur),
        "motif": retour.motif,
        "lignes": [{
            "designation": l.ligne_vente.medicament.nom,
            "numero_lot": l.ligne_vente.lot.numero_lot,
            "quantite": l.quantite, "prix_unitaire": l.prix_unitaire,
            "sous_total": l.sous_total, "remis_en_stock": l.remis_en_stock,
        } for l in retour.lignes.select_related("ligne_vente__medicament",
                                                 "ligne_vente__lot")],
        "montant_total": retour.montant_total,
        "mode_remboursement": retour.get_mode_remboursement_display(),
        "montant_rembourse": retour.montant_rembourse,
    }


                                                                       
                                                                   
                                                                       
def ventes_de_la_periode(date_debut, date_fin):
    return Vente.objects.filter(date_vente__date__range=(date_debut, date_fin))


def chiffre_affaires(date_debut, date_fin):
    brut = somme(ventes_de_la_periode(date_debut, date_fin), "total")
    retours = somme(RetourVente.objects.filter(
        date_retour__date__range=(date_debut, date_fin)), "montant_total")
    return {"brut": brut, "retours": retours, "net": brut - retours}


def encaissements(date_debut, date_fin):
    encaisse = somme(Paiement.objects.filter(
        statut=Paiement.CONFIRME,
        date_confirmation__date__range=(date_debut, date_fin)), "montant")
    rembourse = somme(RetourVente.objects.filter(
        date_retour__date__range=(date_debut, date_fin)), "montant_rembourse")
    return {"encaisse": encaisse, "rembourse": rembourse,
            "net": encaisse - rembourse}


def produits_plus_vendus(date_debut, date_fin, limite=5):
    return (LigneVente.objects
            .filter(vente__date_vente__date__range=(date_debut, date_fin))
            .values("medicament__id", "medicament__nom_commercial")
            .annotate(quantite_vendue=Sum("quantite"),
                      montant=Sum(F("quantite") * F("prix_unitaire"),
                                  output_field=DecimalField(max_digits=14,
                                                            decimal_places=2)))
            .order_by("-quantite_vendue")[:limite])
```

## Fichier `achats/services.py`

```python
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
```

## Fichier `stock/services.py`

```python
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
```

## Fichier `ventes/services.py`

```python
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, F, Q, Sum
from django.utils import timezone

from coeur.audit import enregistrer_audit                                      
from coeur.exceptions import ErreurMetier
from medicaments.models import Medicament
from stock import services as services_stock
from stock.models import LotStock

from .models import (CENTIMES, ZERO, LigneRetour, LigneVente, Paiement,
                     RetourVente, Vente, somme)


def _tracer(utilisateur, action, objet):
    enregistrer_audit(utilisateur, action, str(objet))


def _en_decimal(valeur, nom_champ="montant"):
    try:
        return Decimal(str(valeur)).quantize(CENTIMES)
    except (InvalidOperation, TypeError, ValueError):
        raise ErreurMetier(f"Le champ « {nom_champ} » est invalide.")


                                                                       
              
                                                                       
def chercher_medicaments(texte):
    resultats = (services_stock.medicaments_avec_stock()
             .filter(actif=True)
             .filter(Q(nom_commercial__icontains=texte)
                 | Q(code_barres__icontains=texte))
             .order_by("nom_commercial")[:20])
    medicaments = list(resultats)
    for medicament in medicaments:
        medicament.lots_disponibles = list(
            services_stock.lots_delivrables(medicament))
    return medicaments


def medicament_par_code_barres(code):
    return Medicament.objects.filter(code_barres=code, actif=True).first()


                                                                       
                                                     
                                                                       
class Panier:

    CLE_SESSION = "panier_caisse"

    def __init__(self, requete):
        self.session = requete.session
        self.articles = self.session.get(self.CLE_SESSION, [])

    def _enregistrer(self):
        self.session[self.CLE_SESSION] = self.articles
        self.session.modified = True

    def _verifier(self, medicament, lot, quantite, index_ignore=None):
        if quantite <= 0:
            raise ErreurMetier("La quantité doit être strictement positive.")
        if not medicament.actif:
            raise ErreurMetier(f"« {medicament.nom_commercial} » est archivé : vente impossible.")

        autres = [a for i, a in enumerate(self.articles) if i != index_ignore]
        deja = sum(a["quantite"] for a in autres
                   if a["medicament_id"] == medicament.pk)
        disponible = services_stock.stock_disponible(medicament)
        if deja + quantite > disponible:
            raise ErreurMetier(
                f"Stock insuffisant pour « {medicament.nom_commercial} » : "
                f"{disponible} unité(s) disponible(s).")

        if lot is not None:
            if lot.medicament_id != medicament.pk:
                raise ErreurMetier("Ce lot n'appartient pas à ce médicament.")
            vendable = services_stock.lots_delivrables(medicament).filter(pk=lot.pk)
            if not vendable.exists():
                raise ErreurMetier(
                    f"Le lot {lot.numero_lot} n'est pas vendable "
                    "(périmé, bloqué ou épuisé).")
            premier_lot = services_stock.lots_delivrables(medicament).first()
            if premier_lot is None or premier_lot.pk != lot.pk:
                raise ErreurMetier(
                    "Respectez le FEFO : utilisez le lot dont la péremption arrive en premier.")
            deja_lot = sum(a["quantite"] for a in autres
                           if a["lot_id"] == lot.pk)
            if deja_lot + quantite > lot.quantite_restante:
                raise ErreurMetier(
                    f"Le lot {lot.numero_lot} ne contient que "
                    f"{lot.quantite_restante} unité(s).")

    def ajouter(self, medicament, quantite, lot=None):
        lot_id = lot.pk if lot else None
        index = None
        for i, article in enumerate(self.articles):
            if article["medicament_id"] == medicament.pk and article["lot_id"] == lot_id:
                index = i
        nouvelle_quantite = quantite
        if index is not None:
            nouvelle_quantite += self.articles[index]["quantite"]
        self._verifier(medicament, lot, nouvelle_quantite, index_ignore=index)
        if index is None:
            self.articles.append({"medicament_id": medicament.pk,
                                  "lot_id": lot_id,
                                  "quantite": nouvelle_quantite})
        else:
            self.articles[index]["quantite"] = nouvelle_quantite
        self._enregistrer()

    def modifier(self, index, quantite):
        if not 0 <= index < len(self.articles):
            raise ErreurMetier("Ligne de panier introuvable.")
        article = self.articles[index]
        medicament = Medicament.objects.get(pk=article["medicament_id"])
        lot = LotStock.objects.get(pk=article["lot_id"]) if article["lot_id"] else None
        self._verifier(medicament, lot, quantite, index_ignore=index)
        article["quantite"] = quantite
        self._enregistrer()

    def retirer(self, index):
        if not 0 <= index < len(self.articles):
            raise ErreurMetier("Ligne de panier introuvable.")
        del self.articles[index]
        self._enregistrer()

    def vider(self):
        self.articles = []
        self._enregistrer()

    def est_vide(self):
        return len(self.articles) == 0

    def lignes(self):
        medicaments = Medicament.objects.in_bulk(
            [a["medicament_id"] for a in self.articles])
        lots = LotStock.objects.in_bulk(
            [a["lot_id"] for a in self.articles if a["lot_id"]])
        resultat = []
        for index, article in enumerate(self.articles):
            medicament = medicaments.get(article["medicament_id"])
            if medicament is None:
                continue
            prix = medicament.prix_vente
            resultat.append({
                "index": index,
                "medicament": medicament,
                "lot": lots.get(article["lot_id"]),
                "quantite": article["quantite"],
                "prix_unitaire": prix,
                "sous_total": (prix * article["quantite"]).quantize(CENTIMES),
            })
        return resultat

    def total(self):
        return sum((ligne["sous_total"] for ligne in self.lignes()), ZERO)


                                                                       
                           
                                                                       
def _vendre_ligne(vente, medicament, lot, quantite, utilisateur):
                                                                              
    medicament = Medicament.objects.get(pk=medicament.pk)
    if not medicament.actif:
        raise ErreurMetier(f"« {medicament.nom_commercial} » est archivé : vente impossible.")
    if quantite <= 0:
        raise ErreurMetier("La quantité doit être strictement positive.")

    if lot is not None:
        if lot.medicament_id != medicament.pk:
            raise ErreurMetier("Ce lot n'appartient pas à ce médicament.")
        lot = LotStock.objects.select_for_update().select_related("medicament").get(pk=lot.pk)
        premier_lot = services_stock.lots_delivrables(medicament).first()
        if premier_lot is None or premier_lot.pk != lot.pk:
            raise ErreurMetier(
                "Respectez le FEFO : utilisez le lot dont la péremption arrive en premier.")
        repartition = services_stock.allouer_fefo(medicament, quantite)
    else:
                                                                                
        repartition = services_stock.allouer_fefo(medicament, quantite)

    total_ligne = ZERO
    for lot_alloue, qte in repartition:
                                                                        
        services_stock.enregistrer_sortie(
            lot_alloue, qte, utilisateur, reference=f"Vente {vente.numero}")
        ligne = LigneVente.objects.create(
            vente=vente, medicament=medicament, lot=lot_alloue,
            quantite=qte, prix_unitaire=medicament.prix_vente)
        total_ligne += ligne.sous_total
    return total_ligne


def valider_vente(articles, utilisateur, cle_unicite, client=None,
                  mode=Paiement.ESPECES, montant=None, reference=""):
    if not articles:
        raise ErreurMetier("Le panier est vide.")
    if Vente.objects.filter(cle_unicite=cle_unicite).exists():
        raise ErreurMetier("Cette vente a déjà été validée.")
    montant = _en_decimal(montant, "montant payé")

    try:
        with transaction.atomic():
            vente = Vente.objects.create(utilisateur=utilisateur, client=client,
                                         cle_unicite=cle_unicite)
                                                                
            ordonnees = sorted(articles, key=lambda a: a[1] is None)
            total = ZERO
            for medicament, lot, quantite in ordonnees:
                total += _vendre_ligne(vente, medicament, lot, quantite,
                                       utilisateur)
            vente.total = total.quantize(CENTIMES)
            vente.save(update_fields=["total"])

            if montant < vente.total and client is None:
                raise ErreurMetier(
                    "Un client identifié est obligatoire pour un paiement partiel.")
            creer_paiement(vente, mode, montant, utilisateur, reference)
            _tracer(utilisateur, "Vente validée", f"{vente.numero} - {vente.total}")
    except IntegrityError:
                                                                              
        raise ErreurMetier("Cette vente a déjà été validée.")
    return vente


                                                                       
              
                                                                       
def creer_paiement(vente, mode, montant, utilisateur, reference=""):
    montant = _en_decimal(montant)
    reference = (reference or "").strip()
    if mode not in [code for code, _ in Paiement.MODES]:
        raise ErreurMetier("Mode de paiement inconnu.")
    if montant <= 0:
        raise ErreurMetier("Le montant du paiement doit être strictement positif.")

    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        if montant > vente.reste_a_payer:
            raise ErreurMetier(
                f"Le montant dépasse le reste à payer ({vente.reste_a_payer}).")

        if mode in Paiement.MODES_A_VERIFIER:
            if not reference:
                raise ErreurMetier(
                    "La référence de la transaction est obligatoire "
                    "pour ce mode de paiement.")
            doublon = (Paiement.objects
                       .filter(mode=mode, reference_transaction=reference)
                       .exclude(statut=Paiement.ECHOUE).exists())
            if doublon:
                raise ErreurMetier("Cette référence de transaction a déjà été utilisée.")
            statut = Paiement.EN_ATTENTE
        else:
            statut = Paiement.CONFIRME

        paiement = Paiement.objects.create(
            vente=vente, mode=mode, montant=montant, statut=statut,
            reference_transaction=reference, utilisateur=utilisateur)
        if statut == Paiement.CONFIRME:
            paiement.confirme_par = utilisateur
            paiement.date_confirmation = timezone.now()
            paiement.save(update_fields=["confirme_par", "date_confirmation"])
        _tracer(utilisateur, "Paiement enregistré",
                f"{vente.numero} - {paiement}")
    return paiement


def confirmer_paiement(paiement, utilisateur):
    with transaction.atomic():
        paiement = Paiement.objects.select_for_update().get(pk=paiement.pk)
        if paiement.statut != Paiement.EN_ATTENTE:
            raise ErreurMetier("Ce paiement n'est plus en attente.")
        paiement.statut = Paiement.CONFIRME
        paiement.confirme_par = utilisateur
        paiement.date_confirmation = timezone.now()
        paiement.save(update_fields=["statut", "confirme_par", "date_confirmation"])
        _tracer(utilisateur, "Paiement confirmé", paiement)
    return paiement


def refuser_paiement(paiement, utilisateur):
    with transaction.atomic():
        paiement = Paiement.objects.select_for_update().get(pk=paiement.pk)
        if paiement.statut != Paiement.EN_ATTENTE:
            raise ErreurMetier("Ce paiement n'est plus en attente.")
        paiement.statut = Paiement.ECHOUE
        paiement.save(update_fields=["statut"])
        _tracer(utilisateur, "Paiement refusé", paiement)
    return paiement


                                                                       
                           
                                                                       
def _lot_remettable(lot):
    lot = LotStock.objects.get(pk=lot.pk)
    return (not lot.bloque) and lot.date_peremption >= timezone.localdate()


def enregistrer_retour_vente(vente, utilisateur, lignes_retour, motif,
                             mode_remboursement="aucun", montant_rembourse=None,
                             type_retour=RetourVente.TYPE_RETOUR):
    lignes_retour = [ligne for ligne in lignes_retour if ligne[1] > 0]
    if not lignes_retour:
        raise ErreurMetier("Aucune quantité à retourner.")
    if not (motif or "").strip():
        raise ErreurMetier("Le motif du retour est obligatoire.")

    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        if vente.statut == Vente.RETOURNEE:
            raise ErreurMetier("Cette vente est déjà entièrement retournée.")

        retour = RetourVente.objects.create(
            vente=vente, utilisateur=utilisateur, motif=motif.strip(),
            type_retour=type_retour)

        valeur_retour = ZERO
        for ligne, quantite, remettre in lignes_retour:
            ligne = LigneVente.objects.select_related("lot", "medicament").get(pk=ligne.pk)
            if ligne.vente_id != vente.pk:
                raise ErreurMetier("Cette ligne n'appartient pas à la vente.")
            if quantite > ligne.quantite_restante:
                raise ErreurMetier(
                    f"« {ligne.medicament.nom_commercial} » (lot {ligne.lot.numero_lot}) : "
                    f"il ne reste que {ligne.quantite_restante} unité(s) retournable(s).")
            if remettre:
                if not _lot_remettable(ligne.lot):
                    raise ErreurMetier(
                        f"Le lot {ligne.lot.numero_lot} est périmé ou bloqué : "
                        "la remise en stock est interdite.")
                services_stock.enregistrer_retour(
                    ligne.lot, quantite, utilisateur,
                    reference=f"Retour {retour.numero}", motif=motif.strip())
            ligne_retour = LigneRetour.objects.create(
                retour=retour, ligne_vente=ligne, quantite=quantite,
                prix_unitaire=ligne.prix_unitaire, remis_en_stock=remettre)
            valeur_retour += ligne_retour.sous_total

                                                             
        maximum = max(vente.paye_net - (vente.total_net - valeur_retour), ZERO)
        if montant_rembourse is None:
            montant = maximum if mode_remboursement != "aucun" else ZERO
        else:
            montant = _en_decimal(montant_rembourse, "montant remboursé")
        if montant < 0:
            raise ErreurMetier("Le montant remboursé ne peut pas être négatif.")
        if montant > maximum:
            raise ErreurMetier(
                f"Remboursement trop élevé : maximum autorisé {maximum}.")
        if montant > 0 and mode_remboursement == "aucun":
            raise ErreurMetier("Choisissez un mode de remboursement.")
        if montant == 0:
            mode_remboursement = "aucun"

        retour.montant_total = valeur_retour.quantize(CENTIMES)
        retour.mode_remboursement = mode_remboursement
        retour.montant_rembourse = montant
        retour.save(update_fields=["montant_total", "mode_remboursement",
                                   "montant_rembourse"])

        toutes_retournees = all(l.quantite_restante == 0 for l in vente.lignes.all())
        vente.statut = (Vente.RETOURNEE if toutes_retournees
                        else Vente.PARTIELLEMENT_RETOURNEE)
        vente.save(update_fields=["statut"])
        _tracer(utilisateur, "Retour de vente",
                f"{retour.numero} sur {vente.numero} - remboursé {montant}")
    return retour


def annuler_vente(vente, utilisateur, motif, mode_remboursement="aucun"):
    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        lignes = [(ligne, ligne.quantite_restante, _lot_remettable(ligne.lot))
                  for ligne in vente.lignes.select_related("lot")
                  if ligne.quantite_restante > 0]
        return enregistrer_retour_vente(
            vente, utilisateur, lignes, motif, mode_remboursement,
            type_retour=RetourVente.TYPE_ANNULATION)


                                                                       
                                                 
                                                                       
def _nom_utilisateur(utilisateur):
    return utilisateur.get_full_name() or utilisateur.get_username()


def donnees_recu(vente):
    pharmacie = getattr(settings, "PHARMACIE", {
        "nom": "PharmaGest", "adresse": "", "telephone": "", "nif": ""})
    lignes = [{
        "designation": ligne.medicament.nom_commercial,
        "dosage": ligne.medicament.dosage,
        "numero_lot": ligne.lot.numero_lot,
        "date_peremption": ligne.lot.date_peremption,
        "quantite": ligne.quantite,
        "prix_unitaire": ligne.prix_unitaire,
        "sous_total": ligne.sous_total,
    } for ligne in vente.lignes.select_related("medicament", "lot")]
    paiements = [{
        "mode": p.get_mode_display(), "montant": p.montant,
        "statut": p.get_statut_display(),
        "reference": p.reference_transaction, "date": p.date_paiement,
    } for p in vente.paiements.all()]
    retours = [{
        "numero": r.numero, "date": r.date_retour,
        "montant_total": r.montant_total,
        "montant_rembourse": r.montant_rembourse,
        "mode_remboursement": r.get_mode_remboursement_display(),
    } for r in vente.retours.all()]
    return {
        "pharmacie": pharmacie,
        "numero": vente.numero,
        "date": timezone.localtime(vente.date_vente),
        "caissier": _nom_utilisateur(vente.utilisateur),
        "client": vente.client.nom if vente.client else "Client comptoir",
        "statut": vente.get_statut_display(),
        "lignes": lignes,
        "total": vente.total,
        "total_retourne": vente.total_retourne,
        "total_net": vente.total_net,
        "paiements": paiements,
        "total_paye": vente.total_paye,
        "reste_a_payer": vente.reste_a_payer,
        "statut_paiement": vente.statut_paiement[0],
        "retours": retours,
    }


def donnees_recu_retour(retour):
    return {
        "pharmacie": getattr(settings, "PHARMACIE", {"nom": "PharmaGest"}),
        "numero": retour.numero,
        "vente_numero": retour.vente.numero,
        "date": timezone.localtime(retour.date_retour),
        "type": retour.get_type_retour_display(),
        "responsable": _nom_utilisateur(retour.utilisateur),
        "motif": retour.motif,
        "lignes": [{
            "designation": l.ligne_vente.medicament.nom,
            "numero_lot": l.ligne_vente.lot.numero_lot,
            "quantite": l.quantite, "prix_unitaire": l.prix_unitaire,
            "sous_total": l.sous_total, "remis_en_stock": l.remis_en_stock,
        } for l in retour.lignes.select_related("ligne_vente__medicament",
                                                 "ligne_vente__lot")],
        "montant_total": retour.montant_total,
        "mode_remboursement": retour.get_mode_remboursement_display(),
        "montant_rembourse": retour.montant_rembourse,
    }


                                                                       
                                                                   
                                                                       
def ventes_de_la_periode(date_debut, date_fin):
    return Vente.objects.filter(date_vente__date__range=(date_debut, date_fin))


def chiffre_affaires(date_debut, date_fin):
    brut = somme(ventes_de_la_periode(date_debut, date_fin), "total")
    retours = somme(RetourVente.objects.filter(
        date_retour__date__range=(date_debut, date_fin)), "montant_total")
    return {"brut": brut, "retours": retours, "net": brut - retours}


def encaissements(date_debut, date_fin):
    encaisse = somme(Paiement.objects.filter(
        statut=Paiement.CONFIRME,
        date_confirmation__date__range=(date_debut, date_fin)), "montant")
    rembourse = somme(RetourVente.objects.filter(
        date_retour__date__range=(date_debut, date_fin)), "montant_rembourse")
    return {"encaisse": encaisse, "rembourse": rembourse,
            "net": encaisse - rembourse}


def produits_plus_vendus(date_debut, date_fin, limite=5):
    return (LigneVente.objects
            .filter(vente__date_vente__date__range=(date_debut, date_fin))
            .values("medicament__id", "medicament__nom_commercial")
            .annotate(quantite_vendue=Sum("quantite"),
                      montant=Sum(F("quantite") * F("prix_unitaire"),
                                  output_field=DecimalField(max_digits=14,
                                                            decimal_places=2)))
            .order_by("-quantite_vendue")[:limite])
```

## Fichier `achats/services.py`

```python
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
```

## Fichier `stock/services.py`

```python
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
```

## Fichier `ventes/services.py`

```python
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, F, Q, Sum
from django.utils import timezone

from coeur.audit import enregistrer_audit                                      
from coeur.exceptions import ErreurMetier
from medicaments.models import Medicament
from stock import services as services_stock
from stock.models import LotStock

from .models import (CENTIMES, ZERO, LigneRetour, LigneVente, Paiement,
                     RetourVente, Vente, somme)


def _tracer(utilisateur, action, objet):
    enregistrer_audit(utilisateur, action, str(objet))


def _en_decimal(valeur, nom_champ="montant"):
    try:
        return Decimal(str(valeur)).quantize(CENTIMES)
    except (InvalidOperation, TypeError, ValueError):
        raise ErreurMetier(f"Le champ « {nom_champ} » est invalide.")


                                                                       
              
                                                                       
def chercher_medicaments(texte):
    resultats = (services_stock.medicaments_avec_stock()
             .filter(actif=True)
             .filter(Q(nom_commercial__icontains=texte)
                 | Q(code_barres__icontains=texte))
             .order_by("nom_commercial")[:20])
    medicaments = list(resultats)
    for medicament in medicaments:
        medicament.lots_disponibles = list(
            services_stock.lots_delivrables(medicament))
    return medicaments


def medicament_par_code_barres(code):
    return Medicament.objects.filter(code_barres=code, actif=True).first()


                                                                       
                                                     
                                                                       
class Panier:

    CLE_SESSION = "panier_caisse"

    def __init__(self, requete):
        self.session = requete.session
        self.articles = self.session.get(self.CLE_SESSION, [])

    def _enregistrer(self):
        self.session[self.CLE_SESSION] = self.articles
        self.session.modified = True

    def _verifier(self, medicament, lot, quantite, index_ignore=None):
        if quantite <= 0:
            raise ErreurMetier("La quantité doit être strictement positive.")
        if not medicament.actif:
            raise ErreurMetier(f"« {medicament.nom_commercial} » est archivé : vente impossible.")

        autres = [a for i, a in enumerate(self.articles) if i != index_ignore]
        deja = sum(a["quantite"] for a in autres
                   if a["medicament_id"] == medicament.pk)
        disponible = services_stock.stock_disponible(medicament)
        if deja + quantite > disponible:
            raise ErreurMetier(
                f"Stock insuffisant pour « {medicament.nom_commercial} » : "
                f"{disponible} unité(s) disponible(s).")

        if lot is not None:
            if lot.medicament_id != medicament.pk:
                raise ErreurMetier("Ce lot n'appartient pas à ce médicament.")
            vendable = services_stock.lots_delivrables(medicament).filter(pk=lot.pk)
            if not vendable.exists():
                raise ErreurMetier(
                    f"Le lot {lot.numero_lot} n'est pas vendable "
                    "(périmé, bloqué ou épuisé).")
            premier_lot = services_stock.lots_delivrables(medicament).first()
            if premier_lot is None or premier_lot.pk != lot.pk:
                raise ErreurMetier(
                    "Respectez le FEFO : utilisez le lot dont la péremption arrive en premier.")
            deja_lot = sum(a["quantite"] for a in autres
                           if a["lot_id"] == lot.pk)
            if deja_lot + quantite > lot.quantite_restante:
                raise ErreurMetier(
                    f"Le lot {lot.numero_lot} ne contient que "
                    f"{lot.quantite_restante} unité(s).")

    def ajouter(self, medicament, quantite, lot=None):
        lot_id = lot.pk if lot else None
        index = None
        for i, article in enumerate(self.articles):
            if article["medicament_id"] == medicament.pk and article["lot_id"] == lot_id:
                index = i
        nouvelle_quantite = quantite
        if index is not None:
            nouvelle_quantite += self.articles[index]["quantite"]
        self._verifier(medicament, lot, nouvelle_quantite, index_ignore=index)
        if index is None:
            self.articles.append({"medicament_id": medicament.pk,
                                  "lot_id": lot_id,
                                  "quantite": nouvelle_quantite})
        else:
            self.articles[index]["quantite"] = nouvelle_quantite
        self._enregistrer()

    def modifier(self, index, quantite):
        if not 0 <= index < len(self.articles):
            raise ErreurMetier("Ligne de panier introuvable.")
        article = self.articles[index]
        medicament = Medicament.objects.get(pk=article["medicament_id"])
        lot = LotStock.objects.get(pk=article["lot_id"]) if article["lot_id"] else None
        self._verifier(medicament, lot, quantite, index_ignore=index)
        article["quantite"] = quantite
        self._enregistrer()

    def retirer(self, index):
        if not 0 <= index < len(self.articles):
            raise ErreurMetier("Ligne de panier introuvable.")
        del self.articles[index]
        self._enregistrer()

    def vider(self):
        self.articles = []
        self._enregistrer()

    def est_vide(self):
        return len(self.articles) == 0

    def lignes(self):
        medicaments = Medicament.objects.in_bulk(
            [a["medicament_id"] for a in self.articles])
        lots = LotStock.objects.in_bulk(
            [a["lot_id"] for a in self.articles if a["lot_id"]])
        resultat = []
        for index, article in enumerate(self.articles):
            medicament = medicaments.get(article["medicament_id"])
            if medicament is None:
                continue
            prix = medicament.prix_vente
            resultat.append({
                "index": index,
                "medicament": medicament,
                "lot": lots.get(article["lot_id"]),
                "quantite": article["quantite"],
                "prix_unitaire": prix,
                "sous_total": (prix * article["quantite"]).quantize(CENTIMES),
            })
        return resultat

    def total(self):
        return sum((ligne["sous_total"] for ligne in self.lignes()), ZERO)


                                                                       
                           
                                                                       
def _vendre_ligne(vente, medicament, lot, quantite, utilisateur):
                                                                              
    medicament = Medicament.objects.get(pk=medicament.pk)
    if not medicament.actif:
        raise ErreurMetier(f"« {medicament.nom_commercial} » est archivé : vente impossible.")
    if quantite <= 0:
        raise ErreurMetier("La quantité doit être strictement positive.")

    if lot is not None:
        if lot.medicament_id != medicament.pk:
            raise ErreurMetier("Ce lot n'appartient pas à ce médicament.")
        lot = LotStock.objects.select_for_update().select_related("medicament").get(pk=lot.pk)
        premier_lot = services_stock.lots_delivrables(medicament).first()
        if premier_lot is None or premier_lot.pk != lot.pk:
            raise ErreurMetier(
                "Respectez le FEFO : utilisez le lot dont la péremption arrive en premier.")
        repartition = services_stock.allouer_fefo(medicament, quantite)
    else:
                                                                                
        repartition = services_stock.allouer_fefo(medicament, quantite)

    total_ligne = ZERO
    for lot_alloue, qte in repartition:
                                                                        
        services_stock.enregistrer_sortie(
            lot_alloue, qte, utilisateur, reference=f"Vente {vente.numero}")
        ligne = LigneVente.objects.create(
            vente=vente, medicament=medicament, lot=lot_alloue,
            quantite=qte, prix_unitaire=medicament.prix_vente)
        total_ligne += ligne.sous_total
    return total_ligne


def valider_vente(articles, utilisateur, cle_unicite, client=None,
                  mode=Paiement.ESPECES, montant=None, reference=""):
    if not articles:
        raise ErreurMetier("Le panier est vide.")
    if Vente.objects.filter(cle_unicite=cle_unicite).exists():
        raise ErreurMetier("Cette vente a déjà été validée.")
    montant = _en_decimal(montant, "montant payé")

    try:
        with transaction.atomic():
            vente = Vente.objects.create(utilisateur=utilisateur, client=client,
                                         cle_unicite=cle_unicite)
                                                                
            ordonnees = sorted(articles, key=lambda a: a[1] is None)
            total = ZERO
            for medicament, lot, quantite in ordonnees:
                total += _vendre_ligne(vente, medicament, lot, quantite,
                                       utilisateur)
            vente.total = total.quantize(CENTIMES)
            vente.save(update_fields=["total"])

            if montant < vente.total and client is None:
                raise ErreurMetier(
                    "Un client identifié est obligatoire pour un paiement partiel.")
            creer_paiement(vente, mode, montant, utilisateur, reference)
            _tracer(utilisateur, "Vente validée", f"{vente.numero} - {vente.total}")
    except IntegrityError:
                                                                              
        raise ErreurMetier("Cette vente a déjà été validée.")
    return vente


                                                                       
              
                                                                       
def creer_paiement(vente, mode, montant, utilisateur, reference=""):
    montant = _en_decimal(montant)
    reference = (reference or "").strip()
    if mode not in [code for code, _ in Paiement.MODES]:
        raise ErreurMetier("Mode de paiement inconnu.")
    if montant <= 0:
        raise ErreurMetier("Le montant du paiement doit être strictement positif.")

    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        if montant > vente.reste_a_payer:
            raise ErreurMetier(
                f"Le montant dépasse le reste à payer ({vente.reste_a_payer}).")

        if mode in Paiement.MODES_A_VERIFIER:
            if not reference:
                raise ErreurMetier(
                    "La référence de la transaction est obligatoire "
                    "pour ce mode de paiement.")
            doublon = (Paiement.objects
                       .filter(mode=mode, reference_transaction=reference)
                       .exclude(statut=Paiement.ECHOUE).exists())
            if doublon:
                raise ErreurMetier("Cette référence de transaction a déjà été utilisée.")
            statut = Paiement.EN_ATTENTE
        else:
            statut = Paiement.CONFIRME

        paiement = Paiement.objects.create(
            vente=vente, mode=mode, montant=montant, statut=statut,
            reference_transaction=reference, utilisateur=utilisateur)
        if statut == Paiement.CONFIRME:
            paiement.confirme_par = utilisateur
            paiement.date_confirmation = timezone.now()
            paiement.save(update_fields=["confirme_par", "date_confirmation"])
        _tracer(utilisateur, "Paiement enregistré",
                f"{vente.numero} - {paiement}")
    return paiement


def confirmer_paiement(paiement, utilisateur):
    with transaction.atomic():
        paiement = Paiement.objects.select_for_update().get(pk=paiement.pk)
        if paiement.statut != Paiement.EN_ATTENTE:
            raise ErreurMetier("Ce paiement n'est plus en attente.")
        paiement.statut = Paiement.CONFIRME
        paiement.confirme_par = utilisateur
        paiement.date_confirmation = timezone.now()
        paiement.save(update_fields=["statut", "confirme_par", "date_confirmation"])
        _tracer(utilisateur, "Paiement confirmé", paiement)
    return paiement


def refuser_paiement(paiement, utilisateur):
    with transaction.atomic():
        paiement = Paiement.objects.select_for_update().get(pk=paiement.pk)
        if paiement.statut != Paiement.EN_ATTENTE:
            raise ErreurMetier("Ce paiement n'est plus en attente.")
        paiement.statut = Paiement.ECHOUE
        paiement.save(update_fields=["statut"])
        _tracer(utilisateur, "Paiement refusé", paiement)
    return paiement


                                                                       
                           
                                                                       
def _lot_remettable(lot):
    lot = LotStock.objects.get(pk=lot.pk)
    return (not lot.bloque) and lot.date_peremption >= timezone.localdate()


def enregistrer_retour_vente(vente, utilisateur, lignes_retour, motif,
                             mode_remboursement="aucun", montant_rembourse=None,
                             type_retour=RetourVente.TYPE_RETOUR):
    lignes_retour = [ligne for ligne in lignes_retour if ligne[1] > 0]
    if not lignes_retour:
        raise ErreurMetier("Aucune quantité à retourner.")
    if not (motif or "").strip():
        raise ErreurMetier("Le motif du retour est obligatoire.")

    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        if vente.statut == Vente.RETOURNEE:
            raise ErreurMetier("Cette vente est déjà entièrement retournée.")

        retour = RetourVente.objects.create(
            vente=vente, utilisateur=utilisateur, motif=motif.strip(),
            type_retour=type_retour)

        valeur_retour = ZERO
        for ligne, quantite, remettre in lignes_retour:
            ligne = LigneVente.objects.select_related("lot", "medicament").get(pk=ligne.pk)
            if ligne.vente_id != vente.pk:
                raise ErreurMetier("Cette ligne n'appartient pas à la vente.")
            if quantite > ligne.quantite_restante:
                raise ErreurMetier(
                    f"« {ligne.medicament.nom_commercial} » (lot {ligne.lot.numero_lot}) : "
                    f"il ne reste que {ligne.quantite_restante} unité(s) retournable(s).")
            if remettre:
                if not _lot_remettable(ligne.lot):
                    raise ErreurMetier(
                        f"Le lot {ligne.lot.numero_lot} est périmé ou bloqué : "
                        "la remise en stock est interdite.")
                services_stock.enregistrer_retour(
                    ligne.lot, quantite, utilisateur,
                    reference=f"Retour {retour.numero}", motif=motif.strip())
            ligne_retour = LigneRetour.objects.create(
                retour=retour, ligne_vente=ligne, quantite=quantite,
                prix_unitaire=ligne.prix_unitaire, remis_en_stock=remettre)
            valeur_retour += ligne_retour.sous_total

                                                             
        maximum = max(vente.paye_net - (vente.total_net - valeur_retour), ZERO)
        if montant_rembourse is None:
            montant = maximum if mode_remboursement != "aucun" else ZERO
        else:
            montant = _en_decimal(montant_rembourse, "montant remboursé")
        if montant < 0:
            raise ErreurMetier("Le montant remboursé ne peut pas être négatif.")
        if montant > maximum:
            raise ErreurMetier(
                f"Remboursement trop élevé : maximum autorisé {maximum}.")
        if montant > 0 and mode_remboursement == "aucun":
            raise ErreurMetier("Choisissez un mode de remboursement.")
        if montant == 0:
            mode_remboursement = "aucun"

        retour.montant_total = valeur_retour.quantize(CENTIMES)
        retour.mode_remboursement = mode_remboursement
        retour.montant_rembourse = montant
        retour.save(update_fields=["montant_total", "mode_remboursement",
                                   "montant_rembourse"])

        toutes_retournees = all(l.quantite_restante == 0 for l in vente.lignes.all())
        vente.statut = (Vente.RETOURNEE if toutes_retournees
                        else Vente.PARTIELLEMENT_RETOURNEE)
        vente.save(update_fields=["statut"])
        _tracer(utilisateur, "Retour de vente",
                f"{retour.numero} sur {vente.numero} - remboursé {montant}")
    return retour


def annuler_vente(vente, utilisateur, motif, mode_remboursement="aucun"):
    with transaction.atomic():
        vente = Vente.objects.select_for_update().get(pk=vente.pk)
        lignes = [(ligne, ligne.quantite_restante, _lot_remettable(ligne.lot))
                  for ligne in vente.lignes.select_related("lot")
                  if ligne.quantite_restante > 0]
        return enregistrer_retour_vente(
            vente, utilisateur, lignes, motif, mode_remboursement,
            type_retour=RetourVente.TYPE_ANNULATION)


                                                                       
                                                 
                                                                       
def _nom_utilisateur(utilisateur):
    return utilisateur.get_full_name() or utilisateur.get_username()


def donnees_recu(vente):
    pharmacie = getattr(settings, "PHARMACIE", {
        "nom": "PharmaGest", "adresse": "", "telephone": "", "nif": ""})
    lignes = [{
        "designation": ligne.medicament.nom_commercial,
        "dosage": ligne.medicament.dosage,
        "numero_lot": ligne.lot.numero_lot,
        "date_peremption": ligne.lot.date_peremption,
        "quantite": ligne.quantite,
        "prix_unitaire": ligne.prix_unitaire,
        "sous_total": ligne.sous_total,
    } for ligne in vente.lignes.select_related("medicament", "lot")]
    paiements = [{
        "mode": p.get_mode_display(), "montant": p.montant,
        "statut": p.get_statut_display(),
        "reference": p.reference_transaction, "date": p.date_paiement,
    } for p in vente.paiements.all()]
    retours = [{
        "numero": r.numero, "date": r.date_retour,
        "montant_total": r.montant_total,
        "montant_rembourse": r.montant_rembourse,
        "mode_remboursement": r.get_mode_remboursement_display(),
    } for r in vente.retours.all()]
    return {
        "pharmacie": pharmacie,
        "numero": vente.numero,
        "date": timezone.localtime(vente.date_vente),
        "caissier": _nom_utilisateur(vente.utilisateur),
        "client": vente.client.nom if vente.client else "Client comptoir",
        "statut": vente.get_statut_display(),
        "lignes": lignes,
        "total": vente.total,
        "total_retourne": vente.total_retourne,
        "total_net": vente.total_net,
        "paiements": paiements,
        "total_paye": vente.total_paye,
        "reste_a_payer": vente.reste_a_payer,
        "statut_paiement": vente.statut_paiement[0],
        "retours": retours,
    }


def donnees_recu_retour(retour):
    return {
        "pharmacie": getattr(settings, "PHARMACIE", {"nom": "PharmaGest"}),
        "numero": retour.numero,
        "vente_numero": retour.vente.numero,
        "date": timezone.localtime(retour.date_retour),
        "type": retour.get_type_retour_display(),
        "responsable": _nom_utilisateur(retour.utilisateur),
        "motif": retour.motif,
        "lignes": [{
            "designation": l.ligne_vente.medicament.nom,
            "numero_lot": l.ligne_vente.lot.numero_lot,
            "quantite": l.quantite, "prix_unitaire": l.prix_unitaire,
            "sous_total": l.sous_total, "remis_en_stock": l.remis_en_stock,
        } for l in retour.lignes.select_related("ligne_vente__medicament",
                                                 "ligne_vente__lot")],
        "montant_total": retour.montant_total,
        "mode_remboursement": retour.get_mode_remboursement_display(),
        "montant_rembourse": retour.montant_rembourse,
    }


                                                                       
                                                                   
                                                                       
def ventes_de_la_periode(date_debut, date_fin):
    return Vente.objects.filter(date_vente__date__range=(date_debut, date_fin))


def chiffre_affaires(date_debut, date_fin):
    brut = somme(ventes_de_la_periode(date_debut, date_fin), "total")
    retours = somme(RetourVente.objects.filter(
        date_retour__date__range=(date_debut, date_fin)), "montant_total")
    return {"brut": brut, "retours": retours, "net": brut - retours}


def encaissements(date_debut, date_fin):
    encaisse = somme(Paiement.objects.filter(
        statut=Paiement.CONFIRME,
        date_confirmation__date__range=(date_debut, date_fin)), "montant")
    rembourse = somme(RetourVente.objects.filter(
        date_retour__date__range=(date_debut, date_fin)), "montant_rembourse")
    return {"encaisse": encaisse, "rembourse": rembourse,
            "net": encaisse - rembourse}


def produits_plus_vendus(date_debut, date_fin, limite=5):
    return (LigneVente.objects
            .filter(vente__date_vente__date__range=(date_debut, date_fin))
            .values("medicament__id", "medicament__nom_commercial")
            .annotate(quantite_vendue=Sum("quantite"),
                      montant=Sum(F("quantite") * F("prix_unitaire"),
                                  output_field=DecimalField(max_digits=14,
                                                            decimal_places=2)))
            .order_by("-quantite_vendue")[:limite])
```
