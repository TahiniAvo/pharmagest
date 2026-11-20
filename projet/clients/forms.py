import re

from django import forms

from stock.outils import appliquer_bootstrap
from .models import Client


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["nom", "telephone", "adresse", "actif"]
        labels = {"nom": "Nom du client", "telephone": "Téléphone",
                  "adresse": "Adresse", "actif": "Compte actif"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)

    def clean_telephone(self):
        telephone = (self.cleaned_data.get("telephone") or "").strip()
        if telephone and not re.fullmatch(r"[0-9+ ().-]{6,20}", telephone):
            raise forms.ValidationError("Numéro de téléphone invalide.")
        return telephone