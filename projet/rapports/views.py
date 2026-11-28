from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from datetime import timedelta

from achats import services as services_achats
from medicaments.models import Medicament
from stock import services as services_stock
from stock.outils import acces
from ventes import services as services_ventes
from ventes.models import RetourVente, Vente
from achats.models import CommandeAchat, ReceptionAchat

from . import pdf
from .donnees import achats_de_la_periode
from .formulaires import JoursPeremptionForm, lire_periode


@login_required
def tableau_de_bord(requete):
	aujourdhui = timezone.localdate()
	chiffre = services_ventes.chiffre_affaires(aujourdhui, aujourdhui)
	encaissements = services_ventes.encaissements(aujourdhui, aujourdhui)
	contexte = {
	 "nombre_medicaments": Medicament.objects.filter(actif=True).count(),
	 "ventes_du_jour": services_ventes.ventes_de_la_periode(
	  aujourdhui, aujourdhui).count(),
	 "montant_jour": chiffre["net"],
	 "encaissements_jour": encaissements["net"],
	 "stocks_faibles": services_stock.medicaments_stock_faible(),
	 "ruptures": services_stock.medicaments_en_rupture(),
	 "lots_proches": services_stock.lots_peremption_proche(
	  services_stock.DELAI_ALERTE_PEREMPTION),
	 "lots_perimes": services_stock.lots_perimes(),
	 "top_produits": services_ventes.produits_plus_vendus(
	  aujourdhui - timedelta(days=30), aujourdhui, 5),
	 "achats_mois": achats_de_la_periode(
	  aujourdhui - timedelta(days=30), aujourdhui)[1],
	}
	return render(requete, "rapports/tableau_de_bord.html", contexte)


@login_required
def index(requete):
	_, _, formulaire, _ = lire_periode(requete)
	return render(requete, "rapports/index.html", {
	 "formulaire": formulaire,
	 "delai_peremption": requete.GET.get(
	  "jours", services_stock.DELAI_ALERTE_PEREMPTION),
	})


@acces("ventes.view_vente")
def rapport_ventes_pdf(requete):
	debut, fin, _, valide = lire_periode(requete)
	if not valide:
		return redirect("rapports:index")
	ventes = services_ventes.ventes_de_la_periode(debut, fin).select_related(
	 "utilisateur", "client")
	return pdf.pdf_rapport_ventes(
	 debut, fin, ventes,
	 services_ventes.chiffre_affaires(debut, fin),
	 services_ventes.encaissements(debut, fin),
	 services_ventes.produits_plus_vendus(debut, fin))


@acces("achats.view_commandeachat")
def rapport_achats_pdf(requete):
	debut, fin, _, valide = lire_periode(requete)
	if not valide:
		return redirect("rapports:index")
	commandes, total_commande, total_recu = achats_de_la_periode(debut, fin)
	return pdf.pdf_rapport_achats(
	 debut, fin, commandes, total_commande, total_recu)


@acces("medicaments.view_medicament")
def rapport_stock_pdf(requete):
	medicaments = Medicament.objects.filter(actif=True).select_related("categorie")
	ids_rupture = set(services_stock.medicaments_en_rupture().values_list("pk", flat=True))
	ids_faibles = set(services_stock.medicaments_stock_faible().values_list("pk", flat=True))
	return pdf.pdf_rapport_stock(
	 services_stock.medicaments_avec_stock(), ids_rupture, ids_faibles)


@acces("stock.view_lotstock")
def rapport_peremption_pdf(requete):
	formulaire = JoursPeremptionForm(requete.GET)
	if not formulaire.is_valid():
		return redirect("rapports:index")
	jours = (formulaire.cleaned_data["jours"]
	   or services_stock.DELAI_ALERTE_PEREMPTION)
	return pdf.pdf_rapport_peremption(
	 jours, services_stock.lots_peremption_proche(jours),
	 services_stock.lots_perimes())


@acces("ventes.view_vente")
def recu_pdf(requete, pk):
	vente = get_object_or_404(Vente, pk=pk)
	donnees = services_ventes.donnees_recu(vente)
	donnees_pdf = {
	 **donnees,
	 "utilisateur": donnees["caissier"],
	 "lignes": [{
	  "medicament": ligne["designation"],
	  "lot": ligne["numero_lot"],
	  "quantite": ligne["quantite"],
	  "prix_unitaire": ligne["prix_unitaire"],
	  "sous_total": ligne["sous_total"],
	 } for ligne in donnees["lignes"]],
	}
	return pdf.pdf_recu(donnees_pdf)


@acces("ventes.view_vente")
def facture_pdf(requete, pk):
	reponse = recu_pdf.__wrapped__(requete, pk)
	if reponse.status_code == 200 and reponse["Content-Type"] == "application/pdf":
		vente = get_object_or_404(Vente, pk=pk)
		donnees = services_ventes.donnees_recu(vente)
		donnees_pdf = {
		 **donnees,
		 "utilisateur": donnees["caissier"],
		 "lignes": [{
		  "medicament": ligne["designation"],
		  "lot": ligne["numero_lot"],
		  "quantite": ligne["quantite"],
		  "prix_unitaire": ligne["prix_unitaire"],
		  "sous_total": ligne["sous_total"],
		 } for ligne in donnees["lignes"]],
		}
		return pdf.pdf_recu(donnees_pdf, facture=True)
	return reponse


@acces("ventes.view_retourvente")
def retour_pdf(requete, pk):
	retour = get_object_or_404(
	 RetourVente.objects.select_related("vente", "utilisateur"), pk=pk)
	donnees = services_ventes.donnees_recu_retour(retour)
	donnees_pdf = {
	 **donnees,
	 "utilisateur": donnees["responsable"],
	 "lignes": [{
	  "medicament": ligne["designation"],
	  "lot": ligne["numero_lot"],
	  "quantite": ligne["quantite"],
	  "prix_unitaire": ligne["prix_unitaire"],
	  "sous_total": ligne["sous_total"],
	 } for ligne in donnees["lignes"]],
	}
	return pdf.pdf_retour(donnees_pdf)


@acces("achats.view_commandeachat")
def bon_commande_pdf(requete, pk):
	commande = get_object_or_404(
	 CommandeAchat.objects.select_related("fournisseur", "cree_par"), pk=pk)
	donnees = {
	 "numero": commande.numero,
	 "date": commande.date_commande or commande.date_creation,
	 "statut": commande.get_statut_display(),
	 "utilisateur": commande.cree_par,
	 "fournisseur": {
	  "nom": commande.fournisseur.nom,
	  "adresse": commande.fournisseur.adresse,
	  "telephone": commande.fournisseur.telephone,
	 },
	 "lignes": [{
	  "medicament": f"{ligne.medicament.nom_commercial} {ligne.medicament.dosage}".strip(),
	  "quantite": ligne.quantite_commandee,
	  "prix_unitaire": ligne.prix_achat_unitaire,
	  "sous_total": ligne.sous_total,
	 } for ligne in commande.lignes.select_related("medicament")],
	 "total": commande.montant_total,
	}
	return pdf.pdf_bon_commande(donnees)


@acces("achats.view_receptionachat")
def bon_reception_pdf(requete, pk):
	reception = get_object_or_404(
	 ReceptionAchat.objects.select_related(
	  "commande", "commande__fournisseur", "recu_par"), pk=pk)
	donnees = {
	 "numero": reception.numero,
	 "date": reception.date_reception,
	 "commande_numero": reception.commande.numero,
	 "fournisseur": reception.commande.fournisseur.nom,
	 "utilisateur": reception.recu_par,
	 "lignes": [{
	  "medicament": f"{ligne.ligne_achat.medicament.nom_commercial} {ligne.ligne_achat.medicament.dosage}".strip(),
	  "numero_lot": ligne.lot.numero_lot,
	  "date_peremption": ligne.lot.date_peremption,
	  "quantite": ligne.quantite_recue,
	 } for ligne in reception.lignes.select_related(
	  "ligne_achat__medicament", "lot")],
	}
	return pdf.pdf_bon_reception(donnees)
