from django.conf import settings
from django.urls import NoReverseMatch, reverse

                                                                         
ELEMENTS_MENU = [
    ("Tableau de bord", "rapports:tableau_de_bord", None, "bi-speedometer2"),
    ("Caisse", "ventes:caisse", "ventes.add_vente", "bi-cash-stack"),
    ("Ventes", "ventes:historique", "ventes.view_vente", "bi-receipt"),
    ("Retours", "ventes:liste_retours", "ventes.view_retourvente", "bi-arrow-return-left"),
    ("Médicaments", "medicaments:liste", "medicaments.view_medicament", "bi-capsule"),
    ("Catégories", "medicaments:categories", "medicaments.view_categorie", "bi-tags"),
    ("Stock et lots", "stock:lots", "stock.view_lotstock", "bi-boxes"),
    ("Mouvements de stock", "stock:mouvements", "stock.view_mouvementstock", "bi-arrow-left-right"),
    ("Achats", "achats:liste", "achats.view_commandeachat", "bi-cart-check"),
    ("Fournisseurs", "fournisseurs:liste", "fournisseurs.view_fournisseur", "bi-truck"),
    ("Clients", "clients:liste", "clients.view_client", "bi-people"),
    ("Rapports PDF", "rapports:index", None, "bi-file-earmark-pdf"),
    ("Utilisateurs", "utilisateurs:liste", "utilisateurs.view_utilisateur", "bi-person-gear"),
    ("Journal d'audit", "coeur:journal_audit", "coeur.view_journalaudit", "bi-journal-text"),
]


def navigation(requete):
    infos = getattr(settings, "PHARMACIE", {})
    contexte = {
        "devise": getattr(settings, "DEVISE", "Ar"),
        "nom_pharmacie": infos.get("nom", "PharmaGest"),
    }
    if not requete.user.is_authenticated:
        return contexte

    menu = []
    for libelle, nom_url, permission, icone in ELEMENTS_MENU:
        if permission and not requete.user.has_perm(permission):
            continue
        try:
            adresse = reverse(nom_url)
        except NoReverseMatch:
            continue                                                                  
        menu.append({"libelle": libelle, "adresse": adresse, "icone": icone, "actif": False})

                                                                                  
    meilleur = None
    for element in menu:
        if requete.path.startswith(element["adresse"]):
            if meilleur is None or len(element["adresse"]) > len(meilleur["adresse"]):
                meilleur = element
    if meilleur:
        meilleur["actif"] = True

    contexte["menu_principal"] = menu
    return contexte