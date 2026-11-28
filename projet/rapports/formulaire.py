from django import forms
from django.utils import timezone

from stock.outils import appliquer_bootstrap
from stock.services import DELAI_ALERTE_PEREMPTION


class FiltrePeriodeForm(forms.Form):

    debut = forms.DateField(
        label="Du", required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    fin = forms.DateField(
        label="Au", required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)

    def clean(self):
        donnees = super().clean()
        debut = donnees.get("debut")
        fin = donnees.get("fin")
        if debut and fin and debut > fin:
            raise forms.ValidationError(
                "La date de début doit être antérieure ou égale à la date de fin.")
        return donnees


class JoursPeremptionForm(forms.Form):

    jours = forms.IntegerField(
        label="Péremption dans (jours)", required=False,
        min_value=1, max_value=1095, initial=DELAI_ALERTE_PEREMPTION)


def lire_periode(requete):
    aujourdhui = timezone.localdate()
    debut_defaut = aujourdhui.replace(day=1)

    if "debut" not in requete.GET and "fin" not in requete.GET:
        formulaire = FiltrePeriodeForm(initial={"debut": debut_defaut, "fin": aujourdhui})
        return debut_defaut, aujourdhui, formulaire, True

    formulaire = FiltrePeriodeForm(requete.GET)
    if not formulaire.is_valid():
        return debut_defaut, aujourdhui, formulaire, False

    debut = formulaire.cleaned_data.get("debut") or debut_defaut
    fin = formulaire.cleaned_data.get("fin") or aujourdhui
    if debut > fin:                                              
        formulaire.add_error(None, "La date de début doit être antérieure ou égale à la date de fin.")
        return debut_defaut, aujourdhui, formulaire, False
    return debut, fin, formulaire, True