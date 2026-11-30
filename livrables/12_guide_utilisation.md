# 12. Guide d'utilisation

## Se connecter

Ouvrir `http://127.0.0.1:8000/` et saisir un identifiant avec son mot de passe. Le menu affiche seulement les pages autorisées pour le rôle.

Les rôles disponibles sont Administrateur, Pharmacien responsable, Gestionnaire de stock, Caissier et Responsable de gestion.

## Tableau de bord

Le tableau de bord montre les médicaments actifs, les ventes du jour, les stocks faibles, les ruptures et les péremptions.

## Médicaments et catégories

Depuis **Médicaments**, on peut rechercher, ajouter, modifier, voir ou archiver un médicament. Une photo peut être ajoutée.

Depuis **Catégories**, on peut ajouter ou modifier une catégorie. Une catégorie utilisée ne peut pas être supprimée.

## Fournisseurs et clients

Les fournisseurs peuvent être ajoutés, modifiés, désactivés et consultés avec leur historique d'achat.

Les clients peuvent être ajoutés, modifiés, désactivés et consultés avec leurs ventes. Une vente peut aussi être faite sans client.

## Achats et réceptions

Créer une commande, choisir le fournisseur et ajouter les médicaments.

Valider la commande puis réceptionner tout ou une partie des produits. Il faut saisir le numéro de lot et la date de péremption.

La réception augmente le stock. Une réception est définitive.

## Stock

La page des lots permet de voir les quantités, les péremptions et les lots bloqués.

On peut consulter les mouvements de stock et faire une correction d'inventaire avec un motif.

## Ventes

Dans la caisse, rechercher un médicament ou scanner le code-barres, saisir la quantité et confirmer la vente.

L'application applique le FEFO et refuse les lots périmés ou bloqués. Le paiement peut être enregistré. Les paiements électroniques restent en attente jusqu'à confirmation.

## Retours

Depuis une vente, ouvrir le retour. Saisir la quantité retournée, le motif et le remboursement. Choisir si les articles sont remis en stock.

## Rapports

Depuis **Rapports PDF**, choisir les documents ou ouvrir les boutons PDF depuis les détails des opérations.
