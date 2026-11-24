from django import forms
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator


def acces(permission):
    def decorateur(vue):
        return login_required(permission_required(permission, raise_exception=True)(vue))
    return decorateur


def appliquer_bootstrap(formulaire):
    for champ in formulaire.fields.values():
        if isinstance(champ.widget, forms.CheckboxInput):
            classe = "form-check-input"
        elif isinstance(champ.widget, (forms.Select, forms.SelectMultiple)):
            classe = "form-select"
        else:
            classe = "form-control"
        existante = champ.widget.attrs.get("class", "")
        champ.widget.attrs["class"] = (existante + " " + classe).strip()


def paginer(requete, queryset, par_page=10):
    paginateur = Paginator(queryset, par_page)
    page = paginateur.get_page(requete.GET.get("page"))
    parametres = requete.GET.copy()
    parametres.pop("page", None)
    return page, parametres.urlencode()