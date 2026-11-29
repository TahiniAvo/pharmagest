# 4. HTML, CSS et Bootstrap

Les pages sont faites avec HTML, les templates Django, Bootstrap 5, CSS et JavaScript.

- Templates ;
- Feuille CSS ;
- JavaScript.

Le fichier base.html est utilisé comme modèle commun pour le menu, les messages et le pied de page.

Il y a des pages pour la connexion, les médicaments, les catégories, les fournisseurs, les clients, les achats, les réceptions, les lots, les ventes, les retours et les rapports.

## Fichier `templates/base.html`

```html
{% load static %}
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block titre %}Accueil{% endblock %} — PharmaGest</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" rel="stylesheet">
  <link href="{% static 'css/pharmagest.css' %}" rel="stylesheet">
  {% block styles %}{% endblock %}
</head>
<body>

{# ===== Menu latéral (fixe sur grand écran, tiroir sur mobile) ===== #}
<aside id="menuLateral" class="offcanvas-lg offcanvas-start menu-lateral" tabindex="-1" aria-labelledby="titreMenu">
  <div class="offcanvas-header">
    <span class="marque" id="titreMenu"><i class="bi bi-capsule-pill"></i> PharmaGest</span>
    <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas" data-bs-target="#menuLateral" aria-label="Fermer"></button>
  </div>
  <div class="offcanvas-body">
    <nav class="w-100">
      <div class="marque d-none d-lg-block px-3 py-3"><i class="bi bi-capsule-pill"></i> PharmaGest</div>
      <ul class="nav flex-column px-2">
        {% for element in menu_principal %}
          <li class="nav-item">
            <a class="nav-link {% if element.actif %}active{% endif %}" href="{{ element.adresse }}"
               {% if element.actif %}aria-current="page"{% endif %}>
              <i class="bi {{ element.icone }}"></i> {{ element.libelle }}
            </a>
          </li>
        {% endfor %}
      </ul>
    </nav>
  </div>
</aside>

<div class="contenu-principal">
  {# ===== En-tête et profil utilisateur ===== #}
  <header class="barre-haute d-flex align-items-center justify-content-between px-3 py-2 bg-white border-bottom">
    <button class="btn btn-outline-secondary d-lg-none" type="button"
            data-bs-toggle="offcanvas" data-bs-target="#menuLateral" aria-controls="menuLateral"
            aria-label="Ouvrir le menu">
      <i class="bi bi-list"></i>
    </button>
    <span class="d-none d-lg-inline text-muted">{{ nom_pharmacie }}</span>

    {% if user.is_authenticated %}
    <div class="dropdown">
      <button class="btn btn-light dropdown-toggle" type="button" data-bs-toggle="dropdown" aria-expanded="false">
        <i class="bi bi-person-circle"></i>
        {{ user.get_full_name|default:user.get_username }}
      </button>
      <ul class="dropdown-menu dropdown-menu-end">
        <li class="dropdown-item-text small text-muted">
          Rôle :
          {% for groupe in user.groups.all %}{{ groupe.name }}{% if not forloop.last %}, {% endif %}{% empty %}aucun{% endfor %}
        </li>
        <li><hr class="dropdown-divider"></li>
        {% url 'utilisateurs:mot_de_passe' as url_mot_de_passe %}
        {% if url_mot_de_passe %}
          <li><a class="dropdown-item" href="{{ url_mot_de_passe }}"><i class="bi bi-key"></i> Changer le mot de passe</a></li>
        {% endif %}
        {% url 'utilisateurs:deconnexion' as url_deconnexion %}
        {% if url_deconnexion %}
          <li>
            <form method="post" action="{{ url_deconnexion }}">
              {% csrf_token %}
              <button type="submit" class="dropdown-item"><i class="bi bi-box-arrow-right"></i> Déconnexion</button>
            </form>
          </li>
        {% endif %}
      </ul>
    </div>
    {% endif %}
  </header>

  <main class="p-3 p-lg-4">
    {% include "composants/_message.html" %}
    {% block contenu %}{% endblock %}
  </main>

  <footer class="text-center text-muted small py-3 border-top bg-white">
    PharmaGest — gestion de pharmacie
  </footer>
</div>

{% include "composants/_modal_confirmation.html" %}

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
<script src="{% static 'js/pharmagest.js' %}"></script>
{% block scripts %}{% endblock %}
</body>
</html>
```

## Fichier `static/css/pharmagest.css`

```css

:root {
  --pg-primaire: #0f766e;
  --pg-primaire-fonce: #115e59;
  --pg-menu: #0b3b3a;
  --pg-fond: #f3f6f7;
  --pg-texte: #203332;
  --pg-bordure: #e2e9e8;
  --pg-rayon: 0.9rem;
  --pg-ombre: 0 0.5rem 1.5rem rgba(19, 52, 50, 0.07);
  --pg-largeur-menu: 250px;
  --bs-primary: #0f766e;
  --bs-primary-rgb: 15, 118, 110;
  --bs-link-color: #0f766e;
  --bs-link-hover-color: #115e59;
}

body {
  background-color: var(--pg-fond);
  color: var(--pg-texte);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  line-height: 1.55;
}

h1, h2, h3, h4, h5, h6 { color: #173c39; letter-spacing: -0.025em; }
a { text-underline-offset: 0.18em; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {
  outline: 3px solid rgba(15, 118, 110, 0.28);
  outline-offset: 2px;
}


.btn-primary {
  --bs-btn-bg: #0f766e;
  --bs-btn-border-color: #0f766e;
  --bs-btn-hover-bg: #115e59;
  --bs-btn-hover-border-color: #115e59;
  --bs-btn-active-bg: #134e4a;
  --bs-btn-active-border-color: #134e4a;
  --bs-btn-disabled-bg: #0f766e;
  --bs-btn-disabled-border-color: #0f766e;
}
.btn { border-radius: 0.65rem; font-weight: 550; transition: background-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease; }
.btn-primary:hover { box-shadow: 0 0.25rem 0.75rem rgba(15, 118, 110, 0.2); }
.btn-outline-primary {
  --bs-btn-color: var(--pg-primaire);
  --bs-btn-border-color: rgba(15, 118, 110, 0.38);
  --bs-btn-hover-bg: var(--pg-primaire);
  --bs-btn-hover-border-color: var(--pg-primaire);
  --bs-btn-active-bg: var(--pg-primaire-fonce);
  --bs-btn-active-border-color: var(--pg-primaire-fonce);
}


#menuLateral {
  background-color: var(--pg-menu);
  color: #fff;
  --bs-offcanvas-bg: var(--pg-menu);
  --bs-offcanvas-color: #fff;
  --bs-offcanvas-width: 260px;
}
#menuLateral .marque { font-size: 1.25rem; font-weight: 700; color: #fff; }
#menuLateral .offcanvas-header { padding: 1.25rem 1rem; }
#menuLateral .nav { gap: 0.2rem; }
#menuLateral .nav-link {
  color: rgba(255, 255, 255, 0.8);
  border-radius: 0.65rem;
  padding: 0.6rem 0.9rem;
  margin-bottom: 2px;
  transition: background-color 0.16s ease, color 0.16s ease, transform 0.16s ease;
}
#menuLateral .nav-link i { margin-right: 0.5rem; }
#menuLateral .nav-link:hover { background-color: rgba(255, 255, 255, 0.1); color: #fff; transform: translateX(2px); }
#menuLateral .nav-link.active { background-color: var(--pg-primaire); color: #fff; font-weight: 600; }

@media (min-width: 992px) {
  #menuLateral {
    position: fixed !important;
    top: 0; left: 0; bottom: 0;
    width: var(--pg-largeur-menu) !important;
    height: 100vh !important;
    background-color: var(--pg-menu) !important;
    overflow-y: auto;
  }
  #menuLateral .offcanvas-body { display: block; padding: 0; background: transparent !important; }
  .contenu-principal { margin-left: var(--pg-largeur-menu); }
}

.contenu-principal { min-height: 100vh; display: flex; flex-direction: column; }
.contenu-principal main { flex: 1; }
.barre-haute {
  position: sticky; top: 0; z-index: 1020;
  min-height: 4rem;
  background: rgba(255, 255, 255, 0.94) !important;
  border-color: var(--pg-bordure) !important;
  box-shadow: 0 0.15rem 0.7rem rgba(19, 52, 50, 0.04);
  backdrop-filter: blur(12px);
}
.contenu-principal footer { border-color: var(--pg-bordure) !important; }


.card {
  border: 1px solid var(--pg-bordure) !important;
  border-radius: var(--pg-rayon);
  box-shadow: 0 0.2rem 0.8rem rgba(19, 52, 50, 0.045);
}
.card-header, .card-footer { background-color: rgba(247, 250, 249, 0.8); border-color: var(--pg-bordure); }
.table { --bs-table-border-color: var(--pg-bordure); color: var(--pg-texte); }
.table > :not(caption) > * > * { padding: 0.8rem 0.9rem; vertical-align: middle; }
.table thead th { color: #526563; background-color: #f5f8f7; font-size: 0.82rem; font-weight: 650; letter-spacing: 0.025em; }
.table-responsive { border: 1px solid var(--pg-bordure); border-radius: 0.75rem; }
.table-responsive > .table { margin-bottom: 0; }


.icone-indicateur {
  width: 3rem; height: 3rem; border-radius: 0.75rem;
  display: flex; align-items: center; justify-content: center; font-size: 1.4rem;
  flex-shrink: 0;
}
.carte-indicateur { transition: transform 0.18s ease, box-shadow 0.18s ease; }
.carte-indicateur:hover { transform: translateY(-2px); box-shadow: var(--pg-ombre) !important; }



.form-control, .form-select {
  min-height: 2.65rem;
  border-color: #d5dfdd;
  border-radius: 0.6rem;
}
.form-control:focus, .form-select:focus {
  border-color: var(--pg-primaire);
  box-shadow: 0 0 0 0.22rem rgba(15, 118, 110, 0.14);
}
.form-check-input:checked { background-color: var(--pg-primaire); border-color: var(--pg-primaire); }
.mb-3 > input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]),
.mb-3 > select,
.mb-3 > textarea {
  display: block; width: 100%;
  padding: 0.375rem 0.75rem; font-size: 1rem;
  border: 1px solid #ced4da; border-radius: 0.375rem; background-color: #fff;
}
.mb-3 > input:focus, .mb-3 > select:focus, .mb-3 > textarea:focus {
  outline: 0; border-color: var(--pg-primaire);
  box-shadow: 0 0 0 0.2rem rgba(15, 118, 110, 0.2);
}
.champ-erreur > input, .champ-erreur > select, .champ-erreur > textarea { border-color: #dc3545 !important; }
.errorlist { list-style: none; padding: 0; margin: 0.25rem 0 0; color: #dc3545; font-size: 0.875rem; }


.fond-connexion { background: linear-gradient(135deg, #0b3b3a, #0f766e); }
.carte-connexion { width: 100%; max-width: 420px; }
.carte-connexion.card { border-radius: 1.15rem; box-shadow: 0 1.25rem 3.5rem rgba(4, 33, 32, 0.24) !important; }
.marque-connexion { font-size: 2.5rem; color: var(--pg-primaire); }


.table thead th { white-space: nowrap; }
.barre-produit { height: 0.6rem; }
.dropdown-menu { border: 1px solid var(--pg-bordure); border-radius: 0.75rem; box-shadow: var(--pg-ombre); padding: 0.4rem; }
.dropdown-item { border-radius: 0.45rem; padding: 0.5rem 0.65rem; }
.alert { border: 0; border-radius: 0.75rem; }
.pagination { gap: 0.2rem; }
.page-link { border-radius: 0.45rem; }


@media print {
  #menuLateral, .barre-haute, footer, .no-print { display: none !important; }
  .contenu-principal { margin-left: 0 !important; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; transition-duration: 0.01ms !important; }
}
```

## Fichier `static/js/pharmagest.js`

```javascript

document.addEventListener("DOMContentLoaded", function () {
  var elementModal = document.getElementById("modalConfirmation");
  var modal = (elementModal && window.bootstrap) ? new bootstrap.Modal(elementModal) : null;
  var texteModal = document.getElementById("modalConfirmationTexte");
  var boutonOk = document.getElementById("modalConfirmationOk");
  var actionEnAttente = null;


  document.addEventListener("click", function (evenement) {
    var declencheur = evenement.target.closest("[data-confirmer]");
    if (!declencheur) { return; }
    evenement.preventDefault();

    var message = declencheur.getAttribute("data-confirmer");
    var action = function () {
      var formulaire = declencheur.closest("form");
      if (formulaire && (declencheur.type === "submit")) {
        if (formulaire.requestSubmit) { formulaire.requestSubmit(declencheur); }
        else { formulaire.submit(); }
      } else if (declencheur.href) {
        window.location.href = declencheur.href;
      }
    };

    if (modal) {
      texteModal.textContent = message;
      actionEnAttente = action;
      modal.show();
    } else if (window.confirm(message)) {
      action();
    }
  });

  if (boutonOk) {
    boutonOk.addEventListener("click", function () {
      modal.hide();
      if (actionEnAttente) {
        var action = actionEnAttente;
        actionEnAttente = null;
        action();
      }
    });
  }



  document.addEventListener("submit", function (evenement) {
    var formulaire = evenement.target;
    if (!formulaire.method || formulaire.method.toLowerCase() !== "post") { return; }
    if (formulaire.dataset.envoiEnCours === "1") {
      evenement.preventDefault();
      return;
    }
    formulaire.dataset.envoiEnCours = "1";
    setTimeout(function () {
      if (evenement.defaultPrevented) {
        formulaire.dataset.envoiEnCours = "0";
        return;
      }
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = true;
      });
    }, 0);
  });


  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-envoi-en-cours]").forEach(function (formulaire) {
      formulaire.dataset.envoiEnCours = "0";
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = false;
      });
    });
  });


  document.addEventListener("click", function (evenement) {
    if (evenement.target.closest("[data-imprimer]")) { window.print(); }
  });


  document.querySelectorAll(".alert-success").forEach(function (alerte) {
    setTimeout(function () {
      if (window.bootstrap) { bootstrap.Alert.getOrCreateInstance(alerte).close(); }
    }, 6000);
  });
});
```

## Fichier `templates/base.html`

```html
{% load static %}
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block titre %}Accueil{% endblock %} — PharmaGest</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" rel="stylesheet">
  <link href="{% static 'css/pharmagest.css' %}" rel="stylesheet">
  {% block styles %}{% endblock %}
</head>
<body>

{# ===== Menu latéral (fixe sur grand écran, tiroir sur mobile) ===== #}
<aside id="menuLateral" class="offcanvas-lg offcanvas-start menu-lateral" tabindex="-1" aria-labelledby="titreMenu">
  <div class="offcanvas-header">
    <span class="marque" id="titreMenu"><i class="bi bi-capsule-pill"></i> PharmaGest</span>
    <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas" data-bs-target="#menuLateral" aria-label="Fermer"></button>
  </div>
  <div class="offcanvas-body">
    <nav class="w-100">
      <div class="marque d-none d-lg-block px-3 py-3"><i class="bi bi-capsule-pill"></i> PharmaGest</div>
      <ul class="nav flex-column px-2">
        {% for element in menu_principal %}
          <li class="nav-item">
            <a class="nav-link {% if element.actif %}active{% endif %}" href="{{ element.adresse }}"
               {% if element.actif %}aria-current="page"{% endif %}>
              <i class="bi {{ element.icone }}"></i> {{ element.libelle }}
            </a>
          </li>
        {% endfor %}
      </ul>
    </nav>
  </div>
</aside>

<div class="contenu-principal">
  {# ===== En-tête et profil utilisateur ===== #}
  <header class="barre-haute d-flex align-items-center justify-content-between px-3 py-2 bg-white border-bottom">
    <button class="btn btn-outline-secondary d-lg-none" type="button"
            data-bs-toggle="offcanvas" data-bs-target="#menuLateral" aria-controls="menuLateral"
            aria-label="Ouvrir le menu">
      <i class="bi bi-list"></i>
    </button>
    <span class="d-none d-lg-inline text-muted">{{ nom_pharmacie }}</span>

    {% if user.is_authenticated %}
    <div class="dropdown">
      <button class="btn btn-light dropdown-toggle" type="button" data-bs-toggle="dropdown" aria-expanded="false">
        <i class="bi bi-person-circle"></i>
        {{ user.get_full_name|default:user.get_username }}
      </button>
      <ul class="dropdown-menu dropdown-menu-end">
        <li class="dropdown-item-text small text-muted">
          Rôle :
          {% for groupe in user.groups.all %}{{ groupe.name }}{% if not forloop.last %}, {% endif %}{% empty %}aucun{% endfor %}
        </li>
        <li><hr class="dropdown-divider"></li>
        {% url 'utilisateurs:mot_de_passe' as url_mot_de_passe %}
        {% if url_mot_de_passe %}
          <li><a class="dropdown-item" href="{{ url_mot_de_passe }}"><i class="bi bi-key"></i> Changer le mot de passe</a></li>
        {% endif %}
        {% url 'utilisateurs:deconnexion' as url_deconnexion %}
        {% if url_deconnexion %}
          <li>
            <form method="post" action="{{ url_deconnexion }}">
              {% csrf_token %}
              <button type="submit" class="dropdown-item"><i class="bi bi-box-arrow-right"></i> Déconnexion</button>
            </form>
          </li>
        {% endif %}
      </ul>
    </div>
    {% endif %}
  </header>

  <main class="p-3 p-lg-4">
    {% include "composants/_message.html" %}
    {% block contenu %}{% endblock %}
  </main>

  <footer class="text-center text-muted small py-3 border-top bg-white">
    PharmaGest — gestion de pharmacie
  </footer>
</div>

{% include "composants/_modal_confirmation.html" %}

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
<script src="{% static 'js/pharmagest.js' %}"></script>
{% block scripts %}{% endblock %}
</body>
</html>
```

## Fichier `static/css/pharmagest.css`

```css

:root {
  --pg-primaire: #0f766e;
  --pg-primaire-fonce: #115e59;
  --pg-menu: #0b3b3a;
  --pg-fond: #f3f6f7;
  --pg-texte: #203332;
  --pg-bordure: #e2e9e8;
  --pg-rayon: 0.9rem;
  --pg-ombre: 0 0.5rem 1.5rem rgba(19, 52, 50, 0.07);
  --pg-largeur-menu: 250px;
  --bs-primary: #0f766e;
  --bs-primary-rgb: 15, 118, 110;
  --bs-link-color: #0f766e;
  --bs-link-hover-color: #115e59;
}

body {
  background-color: var(--pg-fond);
  color: var(--pg-texte);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  line-height: 1.55;
}

h1, h2, h3, h4, h5, h6 { color: #173c39; letter-spacing: -0.025em; }
a { text-underline-offset: 0.18em; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {
  outline: 3px solid rgba(15, 118, 110, 0.28);
  outline-offset: 2px;
}


.btn-primary {
  --bs-btn-bg: #0f766e;
  --bs-btn-border-color: #0f766e;
  --bs-btn-hover-bg: #115e59;
  --bs-btn-hover-border-color: #115e59;
  --bs-btn-active-bg: #134e4a;
  --bs-btn-active-border-color: #134e4a;
  --bs-btn-disabled-bg: #0f766e;
  --bs-btn-disabled-border-color: #0f766e;
}
.btn { border-radius: 0.65rem; font-weight: 550; transition: background-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease; }
.btn-primary:hover { box-shadow: 0 0.25rem 0.75rem rgba(15, 118, 110, 0.2); }
.btn-outline-primary {
  --bs-btn-color: var(--pg-primaire);
  --bs-btn-border-color: rgba(15, 118, 110, 0.38);
  --bs-btn-hover-bg: var(--pg-primaire);
  --bs-btn-hover-border-color: var(--pg-primaire);
  --bs-btn-active-bg: var(--pg-primaire-fonce);
  --bs-btn-active-border-color: var(--pg-primaire-fonce);
}


#menuLateral {
  background-color: var(--pg-menu);
  color: #fff;
  --bs-offcanvas-bg: var(--pg-menu);
  --bs-offcanvas-color: #fff;
  --bs-offcanvas-width: 260px;
}
#menuLateral .marque { font-size: 1.25rem; font-weight: 700; color: #fff; }
#menuLateral .offcanvas-header { padding: 1.25rem 1rem; }
#menuLateral .nav { gap: 0.2rem; }
#menuLateral .nav-link {
  color: rgba(255, 255, 255, 0.8);
  border-radius: 0.65rem;
  padding: 0.6rem 0.9rem;
  margin-bottom: 2px;
  transition: background-color 0.16s ease, color 0.16s ease, transform 0.16s ease;
}
#menuLateral .nav-link i { margin-right: 0.5rem; }
#menuLateral .nav-link:hover { background-color: rgba(255, 255, 255, 0.1); color: #fff; transform: translateX(2px); }
#menuLateral .nav-link.active { background-color: var(--pg-primaire); color: #fff; font-weight: 600; }

@media (min-width: 992px) {
  #menuLateral {
    position: fixed !important;
    top: 0; left: 0; bottom: 0;
    width: var(--pg-largeur-menu) !important;
    height: 100vh !important;
    background-color: var(--pg-menu) !important;
    overflow-y: auto;
  }
  #menuLateral .offcanvas-body { display: block; padding: 0; background: transparent !important; }
  .contenu-principal { margin-left: var(--pg-largeur-menu); }
}

.contenu-principal { min-height: 100vh; display: flex; flex-direction: column; }
.contenu-principal main { flex: 1; }
.barre-haute {
  position: sticky; top: 0; z-index: 1020;
  min-height: 4rem;
  background: rgba(255, 255, 255, 0.94) !important;
  border-color: var(--pg-bordure) !important;
  box-shadow: 0 0.15rem 0.7rem rgba(19, 52, 50, 0.04);
  backdrop-filter: blur(12px);
}
.contenu-principal footer { border-color: var(--pg-bordure) !important; }


.card {
  border: 1px solid var(--pg-bordure) !important;
  border-radius: var(--pg-rayon);
  box-shadow: 0 0.2rem 0.8rem rgba(19, 52, 50, 0.045);
}
.card-header, .card-footer { background-color: rgba(247, 250, 249, 0.8); border-color: var(--pg-bordure); }
.table { --bs-table-border-color: var(--pg-bordure); color: var(--pg-texte); }
.table > :not(caption) > * > * { padding: 0.8rem 0.9rem; vertical-align: middle; }
.table thead th { color: #526563; background-color: #f5f8f7; font-size: 0.82rem; font-weight: 650; letter-spacing: 0.025em; }
.table-responsive { border: 1px solid var(--pg-bordure); border-radius: 0.75rem; }
.table-responsive > .table { margin-bottom: 0; }


.icone-indicateur {
  width: 3rem; height: 3rem; border-radius: 0.75rem;
  display: flex; align-items: center; justify-content: center; font-size: 1.4rem;
  flex-shrink: 0;
}
.carte-indicateur { transition: transform 0.18s ease, box-shadow 0.18s ease; }
.carte-indicateur:hover { transform: translateY(-2px); box-shadow: var(--pg-ombre) !important; }



.form-control, .form-select {
  min-height: 2.65rem;
  border-color: #d5dfdd;
  border-radius: 0.6rem;
}
.form-control:focus, .form-select:focus {
  border-color: var(--pg-primaire);
  box-shadow: 0 0 0 0.22rem rgba(15, 118, 110, 0.14);
}
.form-check-input:checked { background-color: var(--pg-primaire); border-color: var(--pg-primaire); }
.mb-3 > input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]),
.mb-3 > select,
.mb-3 > textarea {
  display: block; width: 100%;
  padding: 0.375rem 0.75rem; font-size: 1rem;
  border: 1px solid #ced4da; border-radius: 0.375rem; background-color: #fff;
}
.mb-3 > input:focus, .mb-3 > select:focus, .mb-3 > textarea:focus {
  outline: 0; border-color: var(--pg-primaire);
  box-shadow: 0 0 0 0.2rem rgba(15, 118, 110, 0.2);
}
.champ-erreur > input, .champ-erreur > select, .champ-erreur > textarea { border-color: #dc3545 !important; }
.errorlist { list-style: none; padding: 0; margin: 0.25rem 0 0; color: #dc3545; font-size: 0.875rem; }


.fond-connexion { background: linear-gradient(135deg, #0b3b3a, #0f766e); }
.carte-connexion { width: 100%; max-width: 420px; }
.carte-connexion.card { border-radius: 1.15rem; box-shadow: 0 1.25rem 3.5rem rgba(4, 33, 32, 0.24) !important; }
.marque-connexion { font-size: 2.5rem; color: var(--pg-primaire); }


.table thead th { white-space: nowrap; }
.barre-produit { height: 0.6rem; }
.dropdown-menu { border: 1px solid var(--pg-bordure); border-radius: 0.75rem; box-shadow: var(--pg-ombre); padding: 0.4rem; }
.dropdown-item { border-radius: 0.45rem; padding: 0.5rem 0.65rem; }
.alert { border: 0; border-radius: 0.75rem; }
.pagination { gap: 0.2rem; }
.page-link { border-radius: 0.45rem; }


@media print {
  #menuLateral, .barre-haute, footer, .no-print { display: none !important; }
  .contenu-principal { margin-left: 0 !important; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; transition-duration: 0.01ms !important; }
}
```

## Fichier `static/js/pharmagest.js`

```javascript

document.addEventListener("DOMContentLoaded", function () {
  var elementModal = document.getElementById("modalConfirmation");
  var modal = (elementModal && window.bootstrap) ? new bootstrap.Modal(elementModal) : null;
  var texteModal = document.getElementById("modalConfirmationTexte");
  var boutonOk = document.getElementById("modalConfirmationOk");
  var actionEnAttente = null;


  document.addEventListener("click", function (evenement) {
    var declencheur = evenement.target.closest("[data-confirmer]");
    if (!declencheur) { return; }
    evenement.preventDefault();

    var message = declencheur.getAttribute("data-confirmer");
    var action = function () {
      var formulaire = declencheur.closest("form");
      if (formulaire && (declencheur.type === "submit")) {
        if (formulaire.requestSubmit) { formulaire.requestSubmit(declencheur); }
        else { formulaire.submit(); }
      } else if (declencheur.href) {
        window.location.href = declencheur.href;
      }
    };

    if (modal) {
      texteModal.textContent = message;
      actionEnAttente = action;
      modal.show();
    } else if (window.confirm(message)) {
      action();
    }
  });

  if (boutonOk) {
    boutonOk.addEventListener("click", function () {
      modal.hide();
      if (actionEnAttente) {
        var action = actionEnAttente;
        actionEnAttente = null;
        action();
      }
    });
  }



  document.addEventListener("submit", function (evenement) {
    var formulaire = evenement.target;
    if (!formulaire.method || formulaire.method.toLowerCase() !== "post") { return; }
    if (formulaire.dataset.envoiEnCours === "1") {
      evenement.preventDefault();
      return;
    }
    formulaire.dataset.envoiEnCours = "1";
    setTimeout(function () {
      if (evenement.defaultPrevented) {
        formulaire.dataset.envoiEnCours = "0";
        return;
      }
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = true;
      });
    }, 0);
  });


  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-envoi-en-cours]").forEach(function (formulaire) {
      formulaire.dataset.envoiEnCours = "0";
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = false;
      });
    });
  });


  document.addEventListener("click", function (evenement) {
    if (evenement.target.closest("[data-imprimer]")) { window.print(); }
  });


  document.querySelectorAll(".alert-success").forEach(function (alerte) {
    setTimeout(function () {
      if (window.bootstrap) { bootstrap.Alert.getOrCreateInstance(alerte).close(); }
    }, 6000);
  });
});
```

## Fichier `templates/base.html`

```html
{% load static %}
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block titre %}Accueil{% endblock %} — PharmaGest</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" rel="stylesheet">
  <link href="{% static 'css/pharmagest.css' %}" rel="stylesheet">
  {% block styles %}{% endblock %}
</head>
<body>

{# ===== Menu latéral (fixe sur grand écran, tiroir sur mobile) ===== #}
<aside id="menuLateral" class="offcanvas-lg offcanvas-start menu-lateral" tabindex="-1" aria-labelledby="titreMenu">
  <div class="offcanvas-header">
    <span class="marque" id="titreMenu"><i class="bi bi-capsule-pill"></i> PharmaGest</span>
    <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas" data-bs-target="#menuLateral" aria-label="Fermer"></button>
  </div>
  <div class="offcanvas-body">
    <nav class="w-100">
      <div class="marque d-none d-lg-block px-3 py-3"><i class="bi bi-capsule-pill"></i> PharmaGest</div>
      <ul class="nav flex-column px-2">
        {% for element in menu_principal %}
          <li class="nav-item">
            <a class="nav-link {% if element.actif %}active{% endif %}" href="{{ element.adresse }}"
               {% if element.actif %}aria-current="page"{% endif %}>
              <i class="bi {{ element.icone }}"></i> {{ element.libelle }}
            </a>
          </li>
        {% endfor %}
      </ul>
    </nav>
  </div>
</aside>

<div class="contenu-principal">
  {# ===== En-tête et profil utilisateur ===== #}
  <header class="barre-haute d-flex align-items-center justify-content-between px-3 py-2 bg-white border-bottom">
    <button class="btn btn-outline-secondary d-lg-none" type="button"
            data-bs-toggle="offcanvas" data-bs-target="#menuLateral" aria-controls="menuLateral"
            aria-label="Ouvrir le menu">
      <i class="bi bi-list"></i>
    </button>
    <span class="d-none d-lg-inline text-muted">{{ nom_pharmacie }}</span>

    {% if user.is_authenticated %}
    <div class="dropdown">
      <button class="btn btn-light dropdown-toggle" type="button" data-bs-toggle="dropdown" aria-expanded="false">
        <i class="bi bi-person-circle"></i>
        {{ user.get_full_name|default:user.get_username }}
      </button>
      <ul class="dropdown-menu dropdown-menu-end">
        <li class="dropdown-item-text small text-muted">
          Rôle :
          {% for groupe in user.groups.all %}{{ groupe.name }}{% if not forloop.last %}, {% endif %}{% empty %}aucun{% endfor %}
        </li>
        <li><hr class="dropdown-divider"></li>
        {% url 'utilisateurs:mot_de_passe' as url_mot_de_passe %}
        {% if url_mot_de_passe %}
          <li><a class="dropdown-item" href="{{ url_mot_de_passe }}"><i class="bi bi-key"></i> Changer le mot de passe</a></li>
        {% endif %}
        {% url 'utilisateurs:deconnexion' as url_deconnexion %}
        {% if url_deconnexion %}
          <li>
            <form method="post" action="{{ url_deconnexion }}">
              {% csrf_token %}
              <button type="submit" class="dropdown-item"><i class="bi bi-box-arrow-right"></i> Déconnexion</button>
            </form>
          </li>
        {% endif %}
      </ul>
    </div>
    {% endif %}
  </header>

  <main class="p-3 p-lg-4">
    {% include "composants/_message.html" %}
    {% block contenu %}{% endblock %}
  </main>

  <footer class="text-center text-muted small py-3 border-top bg-white">
    PharmaGest — gestion de pharmacie
  </footer>
</div>

{% include "composants/_modal_confirmation.html" %}

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
<script src="{% static 'js/pharmagest.js' %}"></script>
{% block scripts %}{% endblock %}
</body>
</html>
```

## Fichier `static/css/pharmagest.css`

```css

:root {
  --pg-primaire: #0f766e;
  --pg-primaire-fonce: #115e59;
  --pg-menu: #0b3b3a;
  --pg-fond: #f3f6f7;
  --pg-texte: #203332;
  --pg-bordure: #e2e9e8;
  --pg-rayon: 0.9rem;
  --pg-ombre: 0 0.5rem 1.5rem rgba(19, 52, 50, 0.07);
  --pg-largeur-menu: 250px;
  --bs-primary: #0f766e;
  --bs-primary-rgb: 15, 118, 110;
  --bs-link-color: #0f766e;
  --bs-link-hover-color: #115e59;
}

body {
  background-color: var(--pg-fond);
  color: var(--pg-texte);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  line-height: 1.55;
}

h1, h2, h3, h4, h5, h6 { color: #173c39; letter-spacing: -0.025em; }
a { text-underline-offset: 0.18em; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {
  outline: 3px solid rgba(15, 118, 110, 0.28);
  outline-offset: 2px;
}


.btn-primary {
  --bs-btn-bg: #0f766e;
  --bs-btn-border-color: #0f766e;
  --bs-btn-hover-bg: #115e59;
  --bs-btn-hover-border-color: #115e59;
  --bs-btn-active-bg: #134e4a;
  --bs-btn-active-border-color: #134e4a;
  --bs-btn-disabled-bg: #0f766e;
  --bs-btn-disabled-border-color: #0f766e;
}
.btn { border-radius: 0.65rem; font-weight: 550; transition: background-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease; }
.btn-primary:hover { box-shadow: 0 0.25rem 0.75rem rgba(15, 118, 110, 0.2); }
.btn-outline-primary {
  --bs-btn-color: var(--pg-primaire);
  --bs-btn-border-color: rgba(15, 118, 110, 0.38);
  --bs-btn-hover-bg: var(--pg-primaire);
  --bs-btn-hover-border-color: var(--pg-primaire);
  --bs-btn-active-bg: var(--pg-primaire-fonce);
  --bs-btn-active-border-color: var(--pg-primaire-fonce);
}


#menuLateral {
  background-color: var(--pg-menu);
  color: #fff;
  --bs-offcanvas-bg: var(--pg-menu);
  --bs-offcanvas-color: #fff;
  --bs-offcanvas-width: 260px;
}
#menuLateral .marque { font-size: 1.25rem; font-weight: 700; color: #fff; }
#menuLateral .offcanvas-header { padding: 1.25rem 1rem; }
#menuLateral .nav { gap: 0.2rem; }
#menuLateral .nav-link {
  color: rgba(255, 255, 255, 0.8);
  border-radius: 0.65rem;
  padding: 0.6rem 0.9rem;
  margin-bottom: 2px;
  transition: background-color 0.16s ease, color 0.16s ease, transform 0.16s ease;
}
#menuLateral .nav-link i { margin-right: 0.5rem; }
#menuLateral .nav-link:hover { background-color: rgba(255, 255, 255, 0.1); color: #fff; transform: translateX(2px); }
#menuLateral .nav-link.active { background-color: var(--pg-primaire); color: #fff; font-weight: 600; }

@media (min-width: 992px) {
  #menuLateral {
    position: fixed !important;
    top: 0; left: 0; bottom: 0;
    width: var(--pg-largeur-menu) !important;
    height: 100vh !important;
    background-color: var(--pg-menu) !important;
    overflow-y: auto;
  }
  #menuLateral .offcanvas-body { display: block; padding: 0; background: transparent !important; }
  .contenu-principal { margin-left: var(--pg-largeur-menu); }
}

.contenu-principal { min-height: 100vh; display: flex; flex-direction: column; }
.contenu-principal main { flex: 1; }
.barre-haute {
  position: sticky; top: 0; z-index: 1020;
  min-height: 4rem;
  background: rgba(255, 255, 255, 0.94) !important;
  border-color: var(--pg-bordure) !important;
  box-shadow: 0 0.15rem 0.7rem rgba(19, 52, 50, 0.04);
  backdrop-filter: blur(12px);
}
.contenu-principal footer { border-color: var(--pg-bordure) !important; }


.card {
  border: 1px solid var(--pg-bordure) !important;
  border-radius: var(--pg-rayon);
  box-shadow: 0 0.2rem 0.8rem rgba(19, 52, 50, 0.045);
}
.card-header, .card-footer { background-color: rgba(247, 250, 249, 0.8); border-color: var(--pg-bordure); }
.table { --bs-table-border-color: var(--pg-bordure); color: var(--pg-texte); }
.table > :not(caption) > * > * { padding: 0.8rem 0.9rem; vertical-align: middle; }
.table thead th { color: #526563; background-color: #f5f8f7; font-size: 0.82rem; font-weight: 650; letter-spacing: 0.025em; }
.table-responsive { border: 1px solid var(--pg-bordure); border-radius: 0.75rem; }
.table-responsive > .table { margin-bottom: 0; }


.icone-indicateur {
  width: 3rem; height: 3rem; border-radius: 0.75rem;
  display: flex; align-items: center; justify-content: center; font-size: 1.4rem;
  flex-shrink: 0;
}
.carte-indicateur { transition: transform 0.18s ease, box-shadow 0.18s ease; }
.carte-indicateur:hover { transform: translateY(-2px); box-shadow: var(--pg-ombre) !important; }



.form-control, .form-select {
  min-height: 2.65rem;
  border-color: #d5dfdd;
  border-radius: 0.6rem;
}
.form-control:focus, .form-select:focus {
  border-color: var(--pg-primaire);
  box-shadow: 0 0 0 0.22rem rgba(15, 118, 110, 0.14);
}
.form-check-input:checked { background-color: var(--pg-primaire); border-color: var(--pg-primaire); }
.mb-3 > input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]),
.mb-3 > select,
.mb-3 > textarea {
  display: block; width: 100%;
  padding: 0.375rem 0.75rem; font-size: 1rem;
  border: 1px solid #ced4da; border-radius: 0.375rem; background-color: #fff;
}
.mb-3 > input:focus, .mb-3 > select:focus, .mb-3 > textarea:focus {
  outline: 0; border-color: var(--pg-primaire);
  box-shadow: 0 0 0 0.2rem rgba(15, 118, 110, 0.2);
}
.champ-erreur > input, .champ-erreur > select, .champ-erreur > textarea { border-color: #dc3545 !important; }
.errorlist { list-style: none; padding: 0; margin: 0.25rem 0 0; color: #dc3545; font-size: 0.875rem; }


.fond-connexion { background: linear-gradient(135deg, #0b3b3a, #0f766e); }
.carte-connexion { width: 100%; max-width: 420px; }
.carte-connexion.card { border-radius: 1.15rem; box-shadow: 0 1.25rem 3.5rem rgba(4, 33, 32, 0.24) !important; }
.marque-connexion { font-size: 2.5rem; color: var(--pg-primaire); }


.table thead th { white-space: nowrap; }
.barre-produit { height: 0.6rem; }
.dropdown-menu { border: 1px solid var(--pg-bordure); border-radius: 0.75rem; box-shadow: var(--pg-ombre); padding: 0.4rem; }
.dropdown-item { border-radius: 0.45rem; padding: 0.5rem 0.65rem; }
.alert { border: 0; border-radius: 0.75rem; }
.pagination { gap: 0.2rem; }
.page-link { border-radius: 0.45rem; }


@media print {
  #menuLateral, .barre-haute, footer, .no-print { display: none !important; }
  .contenu-principal { margin-left: 0 !important; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; transition-duration: 0.01ms !important; }
}
```

## Fichier `static/js/pharmagest.js`

```javascript

document.addEventListener("DOMContentLoaded", function () {
  var elementModal = document.getElementById("modalConfirmation");
  var modal = (elementModal && window.bootstrap) ? new bootstrap.Modal(elementModal) : null;
  var texteModal = document.getElementById("modalConfirmationTexte");
  var boutonOk = document.getElementById("modalConfirmationOk");
  var actionEnAttente = null;


  document.addEventListener("click", function (evenement) {
    var declencheur = evenement.target.closest("[data-confirmer]");
    if (!declencheur) { return; }
    evenement.preventDefault();

    var message = declencheur.getAttribute("data-confirmer");
    var action = function () {
      var formulaire = declencheur.closest("form");
      if (formulaire && (declencheur.type === "submit")) {
        if (formulaire.requestSubmit) { formulaire.requestSubmit(declencheur); }
        else { formulaire.submit(); }
      } else if (declencheur.href) {
        window.location.href = declencheur.href;
      }
    };

    if (modal) {
      texteModal.textContent = message;
      actionEnAttente = action;
      modal.show();
    } else if (window.confirm(message)) {
      action();
    }
  });

  if (boutonOk) {
    boutonOk.addEventListener("click", function () {
      modal.hide();
      if (actionEnAttente) {
        var action = actionEnAttente;
        actionEnAttente = null;
        action();
      }
    });
  }



  document.addEventListener("submit", function (evenement) {
    var formulaire = evenement.target;
    if (!formulaire.method || formulaire.method.toLowerCase() !== "post") { return; }
    if (formulaire.dataset.envoiEnCours === "1") {
      evenement.preventDefault();
      return;
    }
    formulaire.dataset.envoiEnCours = "1";
    setTimeout(function () {
      if (evenement.defaultPrevented) {
        formulaire.dataset.envoiEnCours = "0";
        return;
      }
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = true;
      });
    }, 0);
  });


  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-envoi-en-cours]").forEach(function (formulaire) {
      formulaire.dataset.envoiEnCours = "0";
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = false;
      });
    });
  });


  document.addEventListener("click", function (evenement) {
    if (evenement.target.closest("[data-imprimer]")) { window.print(); }
  });


  document.querySelectorAll(".alert-success").forEach(function (alerte) {
    setTimeout(function () {
      if (window.bootstrap) { bootstrap.Alert.getOrCreateInstance(alerte).close(); }
    }, 6000);
  });
});
```
