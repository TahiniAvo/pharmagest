from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from achats.models import LigneAchat
from coeur.models import enregistrer_audit
from stock import services as services_stock
from stock.models import LotStock, MouvementStock
from stock.outils import acces, paginer
from . import services
from .forms import CategorieForm, MedicamentForm
from .models import Categorie, Medicament

TRIS = {
    "nom": "nom_commercial", "-nom": "-nom_commercial",
    "prix": "prix_vente", "-prix": "-prix_vente",
    "stock": "stock_calcule", "-stock": "-stock_calcule",
    "recent": "-date_creation",
}


                                                                          

@acces("medicaments.view_medicament")
def liste_medicaments(requete):
    medicaments = services_stock.medicaments_avec_stock().select_related("categorie")
    q = requete.GET.get("q", "").strip()
    categorie = requete.GET.get("categorie", "")
    statut = requete.GET.get("statut", "actif")
    tri = requete.GET.get("tri", "nom")

    if q:
        medicaments = medicaments.filter(
            Q(nom_commercial__icontains=q) | Q(code_barres__icontains=q)
            | Q(denomination_generique__icontains=q))
    if categorie.isdigit():
        medicaments = medicaments.filter(categorie_id=int(categorie))
    if statut == "actif":
        medicaments = medicaments.filter(actif=True)
    elif statut == "archive":
        medicaments = medicaments.filter(actif=False)
    medicaments = medicaments.order_by(TRIS.get(tri, "nom_commercial"), "id")

    page, parametres = paginer(requete, medicaments)
    return render(requete, "medicaments/liste.html", {
        "page": page, "parametres": parametres, "q": q, "categorie": categorie,
        "statut": statut, "tri": tri, "categories": Categorie.objects.order_by("nom")})


@acces("medicaments.view_medicament")
def detail_medicament(requete, pk):
    medicament = get_object_or_404(Medicament.objects.select_related("categorie"), pk=pk)
    lots = list(LotStock.objects.filter(medicament=medicament).order_by("date_peremption"))
    for lot in lots:
        lot.etat_libelle, lot.etat_classe = services_stock.etat_lot(lot)
                                                           
    mouvements = MouvementStock.objects.filter(
        lot__medicament=medicament).select_related("lot", "utilisateur").order_by("-id")[:10]
    achats = LigneAchat.objects.filter(medicament=medicament).select_related(
        "commande", "commande__fournisseur").order_by("-id")[:10]
    return render(requete, "medicaments/detail.html", {
        "medicament": medicament, "lots": lots, "mouvements": mouvements, "achats": achats,
        "stock": services_stock.stock_disponible(medicament)})


@acces("medicaments.add_medicament")
def creer_medicament(requete):
    if requete.method == "POST":
        formulaire = MedicamentForm(requete.POST, requete.FILES)
        if formulaire.is_valid():
            medicament = formulaire.save()
            enregistrer_audit(requete.user, "Création de médicament", str(medicament))
            messages.success(requete, "Le médicament a été ajouté.")
            return redirect("medicaments:detail", pk=medicament.pk)
    else:
        formulaire = MedicamentForm()
    return render(requete, "medicaments/formulaire.html",
                  {"form": formulaire, "titre_page": "Nouveau médicament"})


@acces("medicaments.change_medicament")
def modifier_medicament(requete, pk):
    medicament = get_object_or_404(Medicament, pk=pk)
    if requete.method == "POST":
        formulaire = MedicamentForm(requete.POST, requete.FILES, instance=medicament)
        if formulaire.is_valid():
            formulaire.save()
            enregistrer_audit(requete.user, "Modification de médicament", str(medicament))
            messages.success(requete, "Le médicament a été modifié.")
            return redirect("medicaments:detail", pk=medicament.pk)
    else:
        formulaire = MedicamentForm(instance=medicament)
    return render(requete, "medicaments/formulaire.html", {
        "form": formulaire, "titre_page": f"Modifier : {medicament.nom_commercial}"})


@acces("medicaments.delete_medicament")
@require_POST
def supprimer_medicament(requete, pk):
    medicament = get_object_or_404(Medicament, pk=pk)
    nom = str(medicament)
    resultat = services.supprimer_ou_archiver(medicament)
    if resultat == "supprime":
        enregistrer_audit(requete.user, "Suppression de médicament", nom)
        messages.success(requete, f"« {nom} » a été supprimé.")
        return redirect("medicaments:liste")
    enregistrer_audit(requete.user, "Archivage de médicament", nom)
    messages.warning(requete, f"« {nom} » possède un historique : il a été archivé.")
    return redirect("medicaments:detail", pk=pk)


@acces("medicaments.change_medicament")
@require_POST
def reactiver_medicament(requete, pk):
    medicament = get_object_or_404(Medicament, pk=pk)
    medicament.actif = True
    medicament.save(update_fields=["actif"])
    enregistrer_audit(requete.user, "Réactivation de médicament", str(medicament))
    messages.success(requete, "Le médicament est de nouveau actif.")
    return redirect("medicaments:detail", pk=pk)


                                                                         

@acces("medicaments.view_categorie")
def liste_categories(requete):
    q = requete.GET.get("q", "").strip()
    categories = Categorie.objects.order_by("nom")
    if q:
        categories = categories.filter(nom__icontains=q)
    page, parametres = paginer(requete, categories)
    for categorie in page.object_list:
        categorie.nb_medicaments = Medicament.objects.filter(categorie=categorie).count()
    return render(requete, "medicaments/categories.html",
                  {"page": page, "parametres": parametres, "q": q})


@acces("medicaments.add_categorie")
def creer_categorie(requete):
    if requete.method == "POST":
        formulaire = CategorieForm(requete.POST)
        if formulaire.is_valid():
            categorie = formulaire.save()
            enregistrer_audit(requete.user, "Création de catégorie", str(categorie))
            messages.success(requete, "La catégorie a été ajoutée.")
            return redirect("medicaments:categories")
    else:
        formulaire = CategorieForm()
    return render(requete, "medicaments/formulaire_categorie.html",
                  {"form": formulaire, "titre_page": "Nouvelle catégorie"})


@acces("medicaments.change_categorie")
def modifier_categorie(requete, pk):
    categorie = get_object_or_404(Categorie, pk=pk)
    if requete.method == "POST":
        formulaire = CategorieForm(requete.POST, instance=categorie)
        if formulaire.is_valid():
            formulaire.save()
            enregistrer_audit(requete.user, "Modification de catégorie", str(categorie))
            messages.success(requete, "La catégorie a été modifiée.")
            return redirect("medicaments:categories")
    else:
        formulaire = CategorieForm(instance=categorie)
    return render(requete, "medicaments/formulaire_categorie.html",
                  {"form": formulaire, "titre_page": f"Modifier : {categorie.nom}"})


@acces("medicaments.delete_categorie")
@require_POST
def supprimer_categorie(requete, pk):
    categorie = get_object_or_404(Categorie, pk=pk)
    if Medicament.objects.filter(categorie=categorie).exists():
        messages.error(requete, "Cette catégorie est utilisée par des médicaments : suppression impossible.")
    else:
        nom = str(categorie)
        categorie.delete()
        enregistrer_audit(requete.user, "Suppression de catégorie", nom)
        messages.success(requete, "La catégorie a été supprimée.")
    return redirect("medicaments:categories")