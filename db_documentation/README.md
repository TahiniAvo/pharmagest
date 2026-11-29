# Documentation Base de Donnees

Ce projet utilise SQLite en developpement et est prevu pour tourner sur PostgreSQL en production.

## Architecture
- Le schema respecte la 3eme forme normale (3NF).
- Les relations sont gerees via les cles etrangeres de Django (ForeignKey, ManyToMany).
- Des index sont ajoutes sur les colonnes souvent recherchees (nom des medicaments, dates des ventes) pour optimiser les requetes.

## Requetes SQL
Le fichier `requetes_metier.sql` contient les requetes brutes (Raw SQL) utilisees pour les rapports.
Cela permet d'eviter les problemes de performance du ORM de Django sur les gros volumes de donnees.

## Comment passer sur PostgreSQL
Pour la production, on installe `psycopg2-binary` et on modifie le fichier `settings.py` :
```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'pharmagest_db',
        'USER': 'postgres',
        'PASSWORD': 'votre_mot_de_passe',
        'HOST': 'localhost',
        'PORT': '5432',
    }
}
