from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (HRFlowable, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from stock.services import etat_lot

from .donnees import date_commande

                                                                         
COULEUR_PRINCIPALE = colors.HexColor("#0f766e")
COULEUR_LIGNE_PAIRE = colors.HexColor("#f1f5f9")

_styles_de_base = getSampleStyleSheet()
STYLE_NORMAL = ParagraphStyle(
    "PgNormal", parent=_styles_de_base["Normal"], fontName="Helvetica", fontSize=9, leading=12)
STYLE_PETIT = ParagraphStyle("PgPetit", parent=STYLE_NORMAL, fontSize=8, textColor=colors.grey)
STYLE_DROITE = ParagraphStyle("PgDroite", parent=STYLE_NORMAL, alignment=TA_RIGHT)
STYLE_TITRE = ParagraphStyle(
    "PgTitre", parent=STYLE_NORMAL, fontName="Helvetica-Bold", fontSize=16, leading=20,
    textColor=COULEUR_PRINCIPALE, alignment=TA_RIGHT)
STYLE_SECTION = ParagraphStyle(
    "PgSection", parent=STYLE_NORMAL, fontName="Helvetica-Bold", fontSize=11, leading=14,
    spaceBefore=10, spaceAfter=4)

INFOS_PHARMACIE_PAR_DEFAUT = {
    "nom": "PharmaGest", "adresse": "", "telephone": "", "email": "",
    "nif": "", "stat": "", "mentions": "",
}


                                                                         
def infos_pharmacie():
    infos = dict(INFOS_PHARMACIE_PAR_DEFAUT)
    infos.update(getattr(settings, "PHARMACIE", {}))
    return infos


def devise():
    return getattr(settings, "DEVISE", "Ar")


def montant(valeur):
    if valeur is None:
        valeur = Decimal("0")
    return f"{Decimal(valeur):.2f}"


def montant_devise(valeur):
    return f"{montant(valeur)} {devise()}"


def texte_date(valeur):
    if not valeur:
        return ""
    if isinstance(valeur, str):
        return valeur
    if hasattr(valeur, "hour"):
        if timezone.is_aware(valeur):
            valeur = timezone.localtime(valeur)
        return valeur.strftime("%d/%m/%Y %H:%M")
    return valeur.strftime("%d/%m/%Y")


def paragraphe(texte, style=STYLE_NORMAL):
    if texte is None:
        texte = ""
    return Paragraph(escape(str(texte)), style)


                                                                        
def entete_document(titre, details):
    infos = infos_pharmacie()
    gauche = [Paragraph("<b>" + escape(infos["nom"]) + "</b>", STYLE_NORMAL)]
    for cle, prefixe in (("adresse", ""), ("telephone", "Tél. : "), ("email", ""),
                         ("nif", "NIF : "), ("stat", "STAT : ")):
        if infos.get(cle):
            gauche.append(paragraphe(prefixe + infos[cle], STYLE_PETIT))

    droite = [Paragraph(escape(titre), STYLE_TITRE)]
    droite += [paragraphe(ligne, STYLE_DROITE) for ligne in details]

    table = Table([[gauche, droite]], colWidths=[9 * cm, 8 * cm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return [table, Spacer(1, 6),
            HRFlowable(width="100%", thickness=1, color=COULEUR_PRINCIPALE), Spacer(1, 8)]


def tableau(entetes, lignes, largeurs, colonnes_droite=()):
    table = Table([entetes] + lignes, colWidths=largeurs, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), COULEUR_PRINCIPALE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COULEUR_LIGNE_PAIRE]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for colonne in colonnes_droite:
        style.append(("ALIGN", (colonne, 0), (colonne, -1), "RIGHT"))
    table.setStyle(TableStyle(style))
    return table


def section(titre, entetes, lignes, largeurs, colonnes_droite=(), message_vide="Aucune donnée."):
    elements = [Paragraph(escape(titre), STYLE_SECTION)]
    if lignes:
        elements.append(tableau(entetes, lignes, largeurs, colonnes_droite))
    else:
        elements.append(paragraphe(message_vide, STYLE_PETIT))
    return elements


def bloc_totaux(paires):
    table = Table([[libelle, valeur] for libelle, valeur in paires],
                  colWidths=[6 * cm, 4 * cm], hAlign="RIGHT")
    table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
    ]))
    return table


def _pied_de_page(canvas, document):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    maintenant = timezone.localtime().strftime("%d/%m/%Y %H:%M")
    canvas.drawString(2 * cm, 1.2 * cm, infos_pharmacie()["nom"] + " — généré le " + maintenant)
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, "Page " + str(document.page))
    canvas.restoreState()


def reponse_pdf(nom_fichier, titre_document, elements):
    tampon = BytesIO()
    document = SimpleDocTemplate(
        tampon, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=1.8 * cm, bottomMargin=2 * cm,
        title=titre_document, author="PharmaGest")
    document.build(elements, onFirstPage=_pied_de_page, onLaterPages=_pied_de_page)
    reponse = HttpResponse(tampon.getvalue(), content_type="application/pdf")
    reponse["Content-Disposition"] = 'inline; filename="' + nom_fichier + '"'
    return reponse


                                                                                     
def _lignes_vente(lignes):
    return [[paragraphe(l["medicament"]), paragraphe(l["lot"]), str(l["quantite"]),
             montant(l["prix_unitaire"]), montant(l["sous_total"])] for l in lignes]


def pdf_recu(donnees, facture=False):
    titre = "FACTURE" if facture else "REÇU DE VENTE"
    elements = entete_document(titre, [
        "N° " + str(donnees["numero"]),
        "Date : " + texte_date(donnees["date"]),
        "Caissier : " + str(donnees["utilisateur"]),
    ])
    elements.append(paragraphe("Client : " + str(donnees.get("client") or "Client comptoir")))
    elements += section(
        "Détail de la vente",
        ["Médicament", "Lot", "Qté", "Prix unit.", "Sous-total"],
        _lignes_vente(donnees["lignes"]),
        [6.5 * cm, 3.5 * cm, 1.8 * cm, 2.6 * cm, 2.6 * cm], (2, 3, 4))
    elements += [Spacer(1, 8), bloc_totaux([("TOTAL", montant_devise(donnees["total"]))])]

    paiements = donnees.get("paiements") or []
    if paiements:
        lignes = [[paragraphe(p["mode"]), montant(p["montant"]), paragraphe(p["statut"])]
                  for p in paiements]
        elements += section("Paiement", ["Mode", "Montant", "Statut"], lignes,
                            [7 * cm, 4 * cm, 6 * cm], (1,))

    mentions = infos_pharmacie()["mentions"]
    if facture and mentions:
        elements += [Spacer(1, 12), paragraphe(mentions, STYLE_PETIT)]
    nom = ("facture_" if facture else "recu_") + str(donnees["numero"]) + ".pdf"
    return reponse_pdf(nom, titre, elements)


def pdf_retour(donnees):
    elements = entete_document("BON DE RETOUR", [
        "N° " + str(donnees["numero"]),
        "Date : " + texte_date(donnees["date"]),
        "Vente d'origine : " + str(donnees["vente_numero"]),
        "Responsable : " + str(donnees["utilisateur"]),
    ])
    elements.append(paragraphe("Motif : " + str(donnees.get("motif") or "non précisé")))
    elements += section(
        "Articles retournés",
        ["Médicament", "Lot", "Qté", "Prix unit.", "Sous-total"],
        _lignes_vente(donnees["lignes"]),
        [6.5 * cm, 3.5 * cm, 1.8 * cm, 2.6 * cm, 2.6 * cm], (2, 3, 4))
    elements += [Spacer(1, 8), bloc_totaux([
        ("Montant du retour", montant_devise(donnees["montant_total"])),
        ("Montant remboursé", montant_devise(donnees["montant_rembourse"])),
    ])]
    return reponse_pdf("retour_" + str(donnees["numero"]) + ".pdf", "Bon de retour", elements)


                                                                                    
def pdf_bon_commande(donnees):
    elements = entete_document("BON DE COMMANDE", [
        "N° " + str(donnees["numero"]),
        "Date : " + texte_date(donnees["date"]),
        "Statut : " + str(donnees["statut"]),
    ])
    fournisseur = donnees["fournisseur"]
    elements.append(paragraphe("Fournisseur : " + str(fournisseur["nom"])))
    if fournisseur.get("adresse"):
        elements.append(paragraphe("Adresse : " + str(fournisseur["adresse"]), STYLE_PETIT))
    if fournisseur.get("telephone"):
        elements.append(paragraphe("Tél. : " + str(fournisseur["telephone"]), STYLE_PETIT))

    lignes = [[paragraphe(l["medicament"]), str(l["quantite"]),
               montant(l["prix_unitaire"]), montant(l["sous_total"])] for l in donnees["lignes"]]
    elements += section("Articles commandés",
                        ["Médicament", "Qté", "Prix d'achat", "Sous-total"], lignes,
                        [8 * cm, 2 * cm, 3.5 * cm, 3.5 * cm], (1, 2, 3))
    elements += [Spacer(1, 8), bloc_totaux([("TOTAL COMMANDÉ", montant_devise(donnees["total"]))])]
    return reponse_pdf("bon_commande_" + str(donnees["numero"]) + ".pdf", "Bon de commande", elements)


def pdf_bon_reception(donnees):
    elements = entete_document("BON DE RÉCEPTION", [
        "N° " + str(donnees["numero"]),
        "Date : " + texte_date(donnees["date"]),
        "Commande : " + str(donnees["commande_numero"]),
        "Reçu par : " + str(donnees["utilisateur"]),
    ])
    elements.append(paragraphe("Fournisseur : " + str(donnees["fournisseur"])))
    lignes = [[paragraphe(l["medicament"]), paragraphe(l["numero_lot"]),
               texte_date(l["date_peremption"]), str(l["quantite"])] for l in donnees["lignes"]]
    elements += section("Marchandises reçues",
                        ["Médicament", "N° de lot", "Péremption", "Qté reçue"], lignes,
                        [7 * cm, 4 * cm, 3.5 * cm, 2.5 * cm], (3,))
    return reponse_pdf("bon_reception_" + str(donnees["numero"]) + ".pdf", "Bon de réception", elements)


                                                                           
def pdf_rapport_stock(medicaments, ids_rupture, ids_faibles):
    lignes = []
    for medicament in medicaments:
        if medicament.pk in ids_rupture:
            etat = "Rupture"
        elif medicament.pk in ids_faibles:
            etat = "Stock faible"
        else:
            etat = "Normal"
        lignes.append([paragraphe(medicament.nom_commercial), paragraphe(medicament.categorie),
                       str(medicament.stock_calcule), str(medicament.seuil_alerte), etat])

    elements = entete_document("RAPPORT DE STOCK", [
        "Édité le " + texte_date(timezone.localtime())])
    elements.append(paragraphe(
        "Le stock indiqué est la quantité vendable (lots valides, non bloqués, non périmés)."))
    elements += section("État du stock",
                        ["Médicament", "Catégorie", "Stock", "Seuil", "État"], lignes,
                        [6 * cm, 4 * cm, 2 * cm, 2 * cm, 3 * cm], (2, 3),
                        "Aucun médicament enregistré.")
    return reponse_pdf("rapport_stock.pdf", "Rapport de stock", elements)


def pdf_rapport_ventes(debut, fin, ventes, ca, encaissements, produits):
    elements = entete_document("RAPPORT DES VENTES", [
        "Période : du " + texte_date(debut) + " au " + texte_date(fin)])

    lignes = [[paragraphe(v.numero), texte_date(v.date_vente), paragraphe(v.utilisateur),
               paragraphe(v.client or "Comptoir"), paragraphe(v.get_statut_display()),
               montant(v.total)] for v in ventes]
    elements += section("Ventes de la période",
                        ["N°", "Date", "Caissier", "Client", "Statut", "Total"], lignes,
                        [2.6 * cm, 3 * cm, 3 * cm, 3 * cm, 3 * cm, 2.4 * cm], (5,),
                        "Aucune vente sur cette période.")

    elements += [Paragraph("Chiffre d'affaires", STYLE_SECTION), bloc_totaux([
        ("Chiffre d'affaires brut", montant_devise(ca["brut"])),
        ("Retours (à déduire)", montant_devise(ca["retours"])),
        ("Chiffre d'affaires net", montant_devise(ca["net"])),
    ])]
    elements += [Paragraph("Encaissements (paiements confirmés)", STYLE_SECTION), bloc_totaux([
        ("Encaissé", montant_devise(encaissements["encaisse"])),
        ("Remboursé", montant_devise(encaissements["rembourse"])),
        ("Encaissement net", montant_devise(encaissements["net"])),
    ])]

    lignes_produits = [[paragraphe(p["medicament__nom_commercial"]), str(p["quantite_vendue"]),
                        montant(p["montant"])] for p in produits]
    elements += section("Produits les plus vendus", ["Médicament", "Quantité", "Montant"],
                        lignes_produits, [9 * cm, 3.5 * cm, 4.5 * cm], (1, 2),
                        "Aucune vente sur cette période.")
    elements += [Spacer(1, 10), paragraphe(
        "Le chiffre d'affaires, les encaissements et le bénéfice sont trois notions différentes. "
        "Ce rapport ne présente aucun bénéfice.", STYLE_PETIT)]
    nom = "rapport_ventes_" + str(debut) + "_" + str(fin) + ".pdf"
    return reponse_pdf(nom, "Rapport des ventes", elements)


def pdf_rapport_achats(debut, fin, commandes, total_commande, total_recu):
    elements = entete_document("RAPPORT DES ACHATS", [
        "Période : du " + texte_date(debut) + " au " + texte_date(fin)])
    lignes = [[paragraphe(c.numero), paragraphe(c.fournisseur), texte_date(date_commande(c)),
               paragraphe(c.get_statut_display()), montant(c.total_calcule),
               montant(c.recu_calcule)] for c in commandes]
    elements += section("Commandes de la période",
                        ["N°", "Fournisseur", "Date", "Statut", "Commandé", "Reçu"], lignes,
                        [2.4 * cm, 4 * cm, 2.8 * cm, 3 * cm, 2.4 * cm, 2.4 * cm], (4, 5),
                        "Aucune commande sur cette période.")
    elements += [Spacer(1, 8), bloc_totaux([
        ("Montant commandé", montant_devise(total_commande)),
        ("Montant reçu", montant_devise(total_recu)),
    ])]
    nom = "rapport_achats_" + str(debut) + "_" + str(fin) + ".pdf"
    return reponse_pdf(nom, "Rapport des achats", elements)


def pdf_rapport_peremption(jours, lots_proches, lots_perimes):
    def lignes_lots(lots):
        return [[paragraphe(lot.medicament), paragraphe(lot.numero_lot),
                 texte_date(lot.date_peremption), str(lot.quantite), etat_lot(lot)[0]]
                for lot in lots]

    entetes = ["Médicament", "N° de lot", "Péremption", "Qté", "État"]
    largeurs = [6 * cm, 3.5 * cm, 3 * cm, 1.8 * cm, 2.7 * cm]
    elements = entete_document("RAPPORT DES PÉREMPTIONS", [
        "Édité le " + texte_date(timezone.localtime())])
    elements += section("Lots périmés encore en stock", entetes, lignes_lots(lots_perimes),
                        largeurs, (3,), "Aucun lot périmé en stock.")
    elements += section("Lots expirant dans les " + str(jours) + " prochains jours", entetes,
                        lignes_lots(lots_proches), largeurs, (3,),
                        "Aucun lot ne expire dans ce délai.".replace("ne expire", "n'expire"))
    return reponse_pdf("rapport_peremption.pdf", "Rapport des péremptions", elements)