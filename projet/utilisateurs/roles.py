
ADMINISTRATEUR = "Administrateur"
PHARMACIEN = "Pharmacien responsable"
GESTIONNAIRE_STOCK = "Gestionnaire de stock"
CAISSIER = "Caissier"
RESPONSABLE_GESTION = "Responsable de gestion"


def _p(app, modele, *actions):
    return [f"{app}.{action}_{modele}" for action in actions]


LECTURE_CATALOGUE = (
    _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
    + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
)
LECTURE_ACHATS = (
    _p("achats", "commandeachat", "view") + _p("achats", "ligneachat", "view")
    + _p("achats", "receptionachat", "view") + _p("achats", "lignereception", "view")
)
LECTURE_STOCK = _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
LECTURE_VENTES = (
    _p("ventes", "vente", "view") + _p("ventes", "lignevente", "view")
    + _p("ventes", "paiement", "view") + _p("ventes", "retourvente", "view")
    + _p("ventes", "ligneretour", "view")
)
TABLEAU_DE_BORD = ["utilisateurs.voir_tableau_de_bord"]
RAPPORTS = ["utilisateurs.voir_statistiques", "utilisateurs.voir_rapports"]

ROLES = {
    ADMINISTRATEUR: (
        _p("utilisateurs", "utilisateur", "add", "change", "view")
        + _p("coeur", "journalaudit", "view")
        + _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("clients", "client", "add", "change", "view")
        + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
    PHARMACIEN: (
        _p("medicaments", "medicament", "add", "change", "delete", "view") + ["medicaments.archiver_medicament"]
        + _p("medicaments", "categorie", "add", "change", "delete", "view")
        + _p("fournisseurs", "fournisseur", "view") + _p("clients", "client", "view")
        + _p("stock", "lotstock", "view") + _p("stock", "mouvementstock", "view")
        + ["stock.bloquer_lot", "stock.corriger_stock"]
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + _p("ventes", "vente", "add", "view") + ["ventes.annuler_vente"]
        + _p("ventes", "lignevente", "view") + _p("ventes", "paiement", "view")
        + _p("ventes", "retourvente", "add", "view") + _p("ventes", "ligneretour", "add", "view")
        + TABLEAU_DE_BORD + ["utilisateurs.voir_rapports"]
    ),
    GESTIONNAIRE_STOCK: (
        _p("fournisseurs", "fournisseur", "add", "change", "view")
        + _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("achats", "commandeachat", "add", "change", "view")
        + _p("achats", "ligneachat", "add", "change", "delete", "view")
        + ["achats.valider_commande", "achats.annuler_commande"]
        + _p("achats", "receptionachat", "add", "view") + _p("achats", "lignereception", "add", "view")
        + LECTURE_STOCK + ["stock.corriger_stock"]
        + TABLEAU_DE_BORD
    ),
    CAISSIER: (
        _p("medicaments", "medicament", "view") + _p("medicaments", "categorie", "view")
        + _p("stock", "lotstock", "view")
        + _p("clients", "client", "add", "change", "view")
        + _p("ventes", "vente", "add", "change", "view")
        + _p("ventes", "lignevente", "add", "change", "delete", "view")
        + _p("ventes", "paiement", "add", "view")
        + TABLEAU_DE_BORD
    ),
    RESPONSABLE_GESTION: (
        LECTURE_CATALOGUE + LECTURE_ACHATS + LECTURE_STOCK + LECTURE_VENTES
        + TABLEAU_DE_BORD + RAPPORTS
    ),
}