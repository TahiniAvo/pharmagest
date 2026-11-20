import re

from django import forms

from stock.outils import appliquer_bootstrap
from .models import Fournisseur


class FournisseurForm(forms.ModelForm):
    class Meta:
        model = Fournisseur
        fields = ["nom", "adresse", "telephone", "email", "numero_fiscal",
                  "contact_principal", "actif"]
        labels = {
            "nom": "Nom ou raison sociale", "adresse": "Adresse", "telephone": "Téléphone",
            "email": "Adresse e-mail", "numero_fiscal": "Numéro fiscal / identifiant professionnel",
            "contact_principal": "Contact principal", "actif": "Fournisseur actif",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)

    def clean_telephone(self):
        telephone = self.cleaned_data["telephone"].strip()
        if telephone and not re.fullmatch(r"[0-9+ ().-]{6,20}", telephone):
            raise forms.ValidationError("Numéro de téléphone invalide.")
        return telephone