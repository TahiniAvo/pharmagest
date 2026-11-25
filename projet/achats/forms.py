from django import forms
from django.db.models import Q
from django.forms import BaseFormSet, BaseInlineFormSet, formset_factory, inlineformset_factory
from django.utils import timezone

from fournisseurs.models import Fournisseur
from medicaments.models import Medicament
from stock.outils import appliquer_bootstrap
from .models import CommandeAchat, LigneAchat, ReceptionAchat


class CommandeAchatForm(forms.ModelForm):
    class Meta:
        model = CommandeAchat
        fields = ["fournisseur", "note"]
        labels = {"fournisseur": "Fournisseur", "note": "Note"}
        widgets = {"note": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
                                                                                      
        self.fields["fournisseur"].queryset = Fournisseur.objects.filter(
            Q(actif=True) | Q(pk=self.instance.fournisseur_id)).order_by("nom")
        appliquer_bootstrap(self)


class LigneAchatForm(forms.ModelForm):
    class Meta:
        model = LigneAchat
        fields = ["medicament", "quantite_commandee", "prix_achat_unitaire"]
        labels = {"medicament": "Médicament", "quantite_commandee": "Quantité",
                  "prix_achat_unitaire": "Prix d'achat unitaire"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["medicament"].queryset = Medicament.objects.filter(
            actif=True).order_by("nom_commercial")
        appliquer_bootstrap(self)

    def clean_quantite_commandee(self):
        quantite = self.cleaned_data["quantite_commandee"]
        if quantite < 1:
            raise forms.ValidationError("La quantité doit être d'au moins 1.")
        return quantite

    def clean_prix_achat_unitaire(self):
        prix = self.cleaned_data["prix_achat_unitaire"]
        if prix <= 0:
            raise forms.ValidationError("Le prix doit être strictement positif.")
        return prix


class BaseLigneAchatFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        medicaments_vus = set()
        for formulaire in self.forms:
            donnees = formulaire.cleaned_data
            if donnees.get("DELETE") or donnees.get("medicament") is None:
                continue
            if donnees["medicament"] in medicaments_vus:
                raise forms.ValidationError("Un même médicament ne peut apparaître qu'une seule fois.")
            medicaments_vus.add(donnees["medicament"])
        if not medicaments_vus:
            raise forms.ValidationError("Ajoutez au moins une ligne à la commande.")


LigneAchatFormSet = inlineformset_factory(
    CommandeAchat, LigneAchat, form=LigneAchatForm, formset=BaseLigneAchatFormSet,
    extra=2, can_delete=True)


                                                                        

class ReceptionForm(forms.ModelForm):
    class Meta:
        model = ReceptionAchat
        fields = ["note"]
        labels = {"note": "Note (bon de livraison, etc.)"}
        widgets = {"note": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)


class LigneReceptionForm(forms.Form):
    ligne_achat_id = forms.IntegerField(widget=forms.HiddenInput)
    quantite = forms.IntegerField(label="Quantité reçue", min_value=0, required=False)
    numero_lot = forms.CharField(label="N° de lot", max_length=50, required=False)
    date_peremption = forms.DateField(
        label="Péremption", required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def __init__(self, *args, commande=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.commande = commande
        appliquer_bootstrap(self)

    def clean(self):
        donnees = super().clean()
                                                                                                     
        ligne = LigneAchat.objects.filter(
            pk=donnees.get("ligne_achat_id"), commande=self.commande).first()
        if ligne is None:
            raise forms.ValidationError("Ligne de commande invalide.")
        quantite = donnees.get("quantite") or 0
        reste = ligne.quantite_commandee - ligne.quantite_recue
        if quantite > reste:
            self.add_error("quantite", f"Maximum {reste} (reste à recevoir).")
        if quantite > 0:
            if not (donnees.get("numero_lot") or "").strip():
                self.add_error("numero_lot", "Numéro de lot obligatoire.")
            peremption = donnees.get("date_peremption")
            if peremption is None:
                self.add_error("date_peremption", "Date de péremption obligatoire.")
            elif peremption <= timezone.localdate():
                self.add_error("date_peremption", "Le lot est déjà périmé.")
        donnees["ligne"] = ligne
        donnees["quantite"] = quantite
        return donnees


class BaseReceptionFormSet(BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        total, vues = 0, set()
        for formulaire in self.forms:
            donnees = formulaire.cleaned_data
            if not donnees:
                continue
            if donnees["ligne_achat_id"] in vues:
                raise forms.ValidationError("Une ligne de commande apparaît en double.")
            vues.add(donnees["ligne_achat_id"])
            total += donnees["quantite"]
        if total <= 0:
            raise forms.ValidationError("Saisissez au moins une quantité reçue.")


ReceptionFormSet = formset_factory(
    LigneReceptionForm, formset=BaseReceptionFormSet, extra=0)