from django import forms

from .outils import appliquer_bootstrap


class AjustementForm(forms.Form):
    quantite_comptee = forms.IntegerField(label="Quantité comptée", min_value=0)
    motif = forms.CharField(label="Motif", max_length=255)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)