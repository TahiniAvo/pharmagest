-- Requetes metier (Raw SQL) pour PharmaGest
-- Le but ici est de montrer les requetes complexes utilisees en production.

-- 1. Chiffre d'affaires par mois (GROUP BY, JOIN, SUM)
SELECT 
    strftime('%Y-%m', date_vente) AS mois,
    COUNT(id) AS nombre_ventes,
    SUM(total_ttc) AS chiffre_affaires
FROM ventes_vente
WHERE statut = 'payee'
GROUP BY mois
ORDER BY mois DESC;

-- 2. Top 5 des medicaments les plus vendus (JOIN multiple, ORDER BY, LIMIT)
SELECT 
    m.nom AS medicament,
    SUM(lv.quantite) AS quantite_totale_vendue
FROM ventes_lignevente lv
JOIN medicaments_medicament m ON lv.medicament_id = m.id
GROUP BY m.nom
ORDER BY quantite_totale_vendue DESC
LIMIT 5;

-- 3. Alertes de stock critique (WHERE, comparaison)
SELECT 
    nom, 
    quantite_stock, 
    seuil_alerte
FROM medicaments_medicament
WHERE quantite_stock <= seuil_alerte;

-- 4. Index pour optimiser la recherche par nom (Performance)
CREATE INDEX idx_medicament_nom ON medicaments_medicament(nom);
