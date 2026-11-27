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