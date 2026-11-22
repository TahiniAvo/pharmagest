from django import forms

from stock.outils import appliquer_bootstrap
from .models import Categorie, Medicament

TAILLE_MAX_PHOTO = 2 * 1024 * 1024        
TYPES_PHOTO = ("image/jpeg", "image/png", "image/webp")


class CategorieForm(forms.ModelForm):
    class Meta:
        model = Categorie
        fields = ["nom", "description"]
        labels = {"nom": "Nom", "description": "Description"}
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)

    def clean_nom(self):
        return self.cleaned_data["nom"].strip()


class MedicamentForm(forms.ModelForm):
    class Meta:
        model = Medicament
        fields = ["nom_commercial", "denomination_generique", "categorie", "forme",
                  "dosage", "laboratoire", "code_barres", "photo", "prix_achat",
                  "prix_vente", "seuil_alerte"]
        labels = {
            "nom_commercial": "Nom commercial",
            "denomination_generique": "Dénomination générique",
            "categorie": "Catégorie",
            "forme": "Forme pharmaceutique",
            "dosage": "Dosage",
            "laboratoire": "Laboratoire",
            "code_barres": "Code-barres",
            "photo": "Photo",
            "prix_achat": "Prix d'achat",
            "prix_vente": "Prix de vente",
            "seuil_alerte": "Seuil d'alerte",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categorie"].queryset = Categorie.objects.order_by("nom")
        appliquer_bootstrap(self)

    def clean_nom_commercial(self):
        return self.cleaned_data["nom_commercial"].strip()

    def clean_code_barres(self):
                                                                                                       
        code = (self.cleaned_data.get("code_barres") or "").strip()
        return code or None

    def clean_prix_achat(self):
        prix = self.cleaned_data["prix_achat"]
        if prix <= 0:
            raise forms.ValidationError("Le prix d'achat doit être strictement positif.")
        return prix

    def clean_prix_vente(self):
        prix = self.cleaned_data["prix_vente"]
        if prix <= 0:
            raise forms.ValidationError("Le prix de vente doit être strictement positif.")
        return prix

    def clean_seuil_alerte(self):
        seuil = self.cleaned_data["seuil_alerte"]
        if seuil < 0:
            raise forms.ValidationError("Le seuil d'alerte ne peut pas être négatif.")
        return seuil

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
                                                                              
        if photo and hasattr(photo, "content_type"):
            if photo.size > TAILLE_MAX_PHOTO:
                raise forms.ValidationError("La photo ne doit pas dépasser 2 Mo.")
            if photo.content_type not in TYPES_PHOTO:
                raise forms.ValidationError("Formats acceptés : JPEG, PNG ou WebP.")
        return photo