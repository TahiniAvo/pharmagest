# PharmaGest

Application de gestion de pharmacie faite avec Django. C'est mon projet le plus gros pour l'instant.

## Ce que ca fait

- Ventes et achats. On peut faire des factures et recevoir des commandes.
- Gestion des clients, fournisseurs et medicaments.
- Suivi du stock avec alertes.
- Rapports et tableau de bord.
- Authentification et permissions.

## Comment lancer

`ash
python -m venv venv
venv\Scripts\activate
pip install -r projet/requirements.txt
python projet/manage.py migrate
python projet/manage.py runserver
`",
",


Le projet est dans le dossier projet. Il y a aussi un dossier livrables avec la documentation de conception et un dossier db_documentation pour les requetes SQL.
