# 2. Base de données et migrations

La base utilisée est db.sqlite3. Les réglages sont dans config/settings.py.

Chaque application possède un dossier `migrations` avec les changements de la base. Pour vérifier les migrations :

```powershell
python manage.py makemigrations --check --dry-run
python manage.py migrate
```

Pour sauvegarder le projet, on peut arrêter Django et copier le fichier `db.sqlite3`. Pour remettre une sauvegarde, il faut remplacer ce fichier puis relancer Django.


## Configuration SQLite

## Fichier `config/settings.py`

```python
import os
from pathlib import Path

from django.contrib.messages import constants as niveaux_messages

BASE_DIR = Path(__file__).resolve().parent.parent

                                                                                           
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "cle-de-developpement-a-changer-en-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
                                                           
    "coeur",
    "utilisateurs",
    "medicaments",
    "fournisseurs",
    "clients",
    "stock",
    "achats",
    "ventes",
    "rapports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "coeur.context_processors.parametres_pharmacie",
                "rapports.contexte.navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

                                           
                                                                                   
                                               
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }
}

                                                                          
AUTH_USER_MODEL = "utilisateurs.Utilisateur"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "utilisateurs:connexion"
LOGIN_REDIRECT_URL = "rapports:tableau_de_bord"
LOGOUT_REDIRECT_URL = "utilisateurs:connexion"
PASSWORD_RESET_TIMEOUT = 60 * 60 * 2                                             

                                                            
EMAIL_BACKEND = os.environ.get("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = "PharmaGest <no-reply@pharmagest.mg>"

                 
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Indian/Antananarivo"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

                                                                       
MESSAGE_TAGS = {niveaux_messages.ERROR: "danger"}

                                 
PHARMACIE_NOM = "Pharmacie PharmaGest"
PHARMACIE_ADRESSE = "Antananarivo, Madagascar"
PHARMACIE_TELEPHONE = "+261 00 00 000 00"
DEVISE = "Ar"
JOURS_ALERTE_PEREMPTION = 90                                                             
LIGNES_PAR_PAGE = 10                                            

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True

PHARMACIE = {                                                    
    "nom": "Pharmacie …", "adresse": "…", "telephone": "…", "email": "…",
    "nif": "…", "stat": "…", "mentions": "Mentions légales de la facture…",
}
```

## Organisation des migrations

- `achats/migrations/` : 0001_initial.py, 0002_initial.py, __init__.py
- `clients/migrations/` : 0001_initial.py, __init__.py
- `coeur/migrations/` : 0001_initial.py, 0002_initial.py, __init__.py
- `fournisseurs/migrations/` : 0001_initial.py, __init__.py
- `medicaments/migrations/` : 0001_initial.py, __init__.py
- `rapports/migrations/` : __init__.py
- `stock/migrations/` : 0001_initial.py, 0002_initial.py, 0003_alter_mouvementstock_type_mouvement.py, __init__.py
- `utilisateurs/migrations/` : 0001_initial.py, __init__.py
- `ventes/migrations/` : 0001_initial.py, 0002_alter_vente_options.py, 0003_alter_vente_cle_unicite.py, __init__.py

La base SQLite est fournie sous le nom `db.sqlite3`. Elle peut être sauvegardée en arrêtant le serveur puis en faisant une copie de ce fichier.


## Configuration SQLite

## Fichier `config/settings.py`

```python
import os
from pathlib import Path

from django.contrib.messages import constants as niveaux_messages

BASE_DIR = Path(__file__).resolve().parent.parent

                                                                                           
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "cle-de-developpement-a-changer-en-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
                                                           
    "coeur",
    "utilisateurs",
    "medicaments",
    "fournisseurs",
    "clients",
    "stock",
    "achats",
    "ventes",
    "rapports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "coeur.context_processors.parametres_pharmacie",
                "rapports.contexte.navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

                                           
                                                                                   
                                               
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }
}

                                                                          
AUTH_USER_MODEL = "utilisateurs.Utilisateur"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "utilisateurs:connexion"
LOGIN_REDIRECT_URL = "rapports:tableau_de_bord"
LOGOUT_REDIRECT_URL = "utilisateurs:connexion"
PASSWORD_RESET_TIMEOUT = 60 * 60 * 2                                             

                                                            
EMAIL_BACKEND = os.environ.get("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = "PharmaGest <no-reply@pharmagest.mg>"

                 
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Indian/Antananarivo"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

                                                                       
MESSAGE_TAGS = {niveaux_messages.ERROR: "danger"}

                                 
PHARMACIE_NOM = "Pharmacie PharmaGest"
PHARMACIE_ADRESSE = "Antananarivo, Madagascar"
PHARMACIE_TELEPHONE = "+261 00 00 000 00"
DEVISE = "Ar"
JOURS_ALERTE_PEREMPTION = 90                                                             
LIGNES_PAR_PAGE = 10                                            

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True

PHARMACIE = {                                                    
    "nom": "Pharmacie …", "adresse": "…", "telephone": "…", "email": "…",
    "nif": "…", "stat": "…", "mentions": "Mentions légales de la facture…",
}
```

## Organisation des migrations

- `achats/migrations/` : 0001_initial.py, 0002_initial.py, __init__.py
- `clients/migrations/` : 0001_initial.py, __init__.py
- `coeur/migrations/` : 0001_initial.py, 0002_initial.py, __init__.py
- `fournisseurs/migrations/` : 0001_initial.py, __init__.py
- `medicaments/migrations/` : 0001_initial.py, __init__.py
- `rapports/migrations/` : __init__.py
- `stock/migrations/` : 0001_initial.py, 0002_initial.py, 0003_alter_mouvementstock_type_mouvement.py, __init__.py
- `utilisateurs/migrations/` : 0001_initial.py, __init__.py
- `ventes/migrations/` : 0001_initial.py, 0002_alter_vente_options.py, 0003_alter_vente_cle_unicite.py, __init__.py

La base SQLite est fournie sous le nom `db.sqlite3`. Elle peut être sauvegardée en arrêtant le serveur puis en faisant une copie de ce fichier.


## Configuration SQLite

## Fichier `config/settings.py`

```python
import os
from pathlib import Path

from django.contrib.messages import constants as niveaux_messages

BASE_DIR = Path(__file__).resolve().parent.parent

                                                                                           
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "cle-de-developpement-a-changer-en-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
                                                           
    "coeur",
    "utilisateurs",
    "medicaments",
    "fournisseurs",
    "clients",
    "stock",
    "achats",
    "ventes",
    "rapports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "coeur.context_processors.parametres_pharmacie",
                "rapports.contexte.navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

                                           
                                                                                   
                                               
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }
}

                                                                          
AUTH_USER_MODEL = "utilisateurs.Utilisateur"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "utilisateurs:connexion"
LOGIN_REDIRECT_URL = "rapports:tableau_de_bord"
LOGOUT_REDIRECT_URL = "utilisateurs:connexion"
PASSWORD_RESET_TIMEOUT = 60 * 60 * 2                                             

                                                            
EMAIL_BACKEND = os.environ.get("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = "PharmaGest <no-reply@pharmagest.mg>"

                 
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Indian/Antananarivo"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

                                                                       
MESSAGE_TAGS = {niveaux_messages.ERROR: "danger"}

                                 
PHARMACIE_NOM = "Pharmacie PharmaGest"
PHARMACIE_ADRESSE = "Antananarivo, Madagascar"
PHARMACIE_TELEPHONE = "+261 00 00 000 00"
DEVISE = "Ar"
JOURS_ALERTE_PEREMPTION = 90                                                             
LIGNES_PAR_PAGE = 10                                            

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True

PHARMACIE = {                                                    
    "nom": "Pharmacie …", "adresse": "…", "telephone": "…", "email": "…",
    "nif": "…", "stat": "…", "mentions": "Mentions légales de la facture…",
}
```

## Organisation des migrations

- `achats/migrations/` : 0001_initial.py, 0002_initial.py, __init__.py
- `clients/migrations/` : 0001_initial.py, __init__.py
- `coeur/migrations/` : 0001_initial.py, 0002_initial.py, __init__.py
- `fournisseurs/migrations/` : 0001_initial.py, __init__.py
- `medicaments/migrations/` : 0001_initial.py, __init__.py
- `rapports/migrations/` : __init__.py
- `stock/migrations/` : 0001_initial.py, 0002_initial.py, 0003_alter_mouvementstock_type_mouvement.py, __init__.py
- `utilisateurs/migrations/` : 0001_initial.py, __init__.py
- `ventes/migrations/` : 0001_initial.py, 0002_alter_vente_options.py, 0003_alter_vente_cle_unicite.py, __init__.py

La base SQLite est fournie sous le nom `db.sqlite3`. Elle peut être sauvegardée en arrêtant le serveur puis en faisant une copie de ce fichier.
