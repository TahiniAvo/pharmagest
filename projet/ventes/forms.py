from decimal import Decimal

from django import forms

from clients.models import Client
from medicaments.models import Medicament
from stock.models import LotStock
from stock.outils import appliquer_bootstrap

from .models import Paiement, RetourVente, Vente


class AjoutPanierForm(forms.Form):
    medicament = forms.ModelChoiceField(
        queryset=Medicament.objects.filter(actif=True))
    lot = forms.ModelChoiceField(queryset=LotStock.objects.all(),
                                 required=False)
    quantite = forms.IntegerField(
        min_value=1, error_messages={"min_value": "La quantité doit être au moins 1."})


class CodeBarresForm(forms.Form):
    code = forms.CharField(max_length=50, label="Code-barres")


class ValidationVenteForm(forms.Form):

    cle_unicite = forms.UUIDField(widget=forms.HiddenInput())
    client = forms.ModelChoiceField(
        queryset=Client.objects.order_by("nom"), required=False,
        empty_label="Client comptoir (non identifié)", label="Client")
    mode_paiement = forms.ChoiceField(choices=Paiement.MODES,
                                      label="Mode de paiement")
    montant_paye = forms.DecimalField(
        label="Montant payé", max_digits=12, decimal_places=2,
        min_value=Decimal("0.01"))
    reference_transaction = forms.CharField(
        label="Référence de transaction", max_length=100, required=False,
        help_text="Obligatoire pour mobile money, carte et autres moyens.")

    def __init__(self, *args, total=Decimal("0"), **kwargs):
        super().__init__(*args, **kwargs)
        self.total = total
        appliquer_bootstrap(self)

    def clean(self):
        donnees = super().clean()
        montant = donnees.get("montant_paye")
        mode = donnees.get("mode_paiement")
        if montant is not None:
            if montant > self.total:
                self.add_error("montant_paye",
                               "Le montant payé ne peut pas dépasser le total.")
            elif montant < self.total and not donnees.get("client"):
                self.add_error("client",
                               "Un client identifié est obligatoire pour un paiement partiel.")
        if mode in Paiement.MODES_A_VERIFIER and not donnees.get("reference_transaction"):
            self.add_error("reference_transaction",
                           "La référence de transaction est obligatoire.")
        return donnees


class PaiementForm(forms.Form):
    mode = forms.ChoiceField(choices=Paiement.MODES, label="Mode de paiement")
    montant = forms.DecimalField(label="Montant", max_digits=12,
                                 decimal_places=2, min_value=Decimal("0.01"))
    reference_transaction = forms.CharField(label="Référence de transaction",
                                            max_length=100, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)


class FiltreVentesForm(forms.Form):
    q = forms.CharField(label="Numéro ou client", required=False)
    statut = forms.ChoiceField(
        label="Statut", required=False,
        choices=[("", "Tous les statuts")] + Vente.STATUTS)
    date_debut = forms.DateField(
        label="Du", required=False,
        widget=forms.DateInput(attrs={"type": "date"}))
    date_fin = forms.DateField(
        label="Au", required=False,
        widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)


class RetourVenteForm(forms.Form):

    motif = forms.CharField(label="Motif du retour",
                            widget=forms.Textarea(attrs={"rows": 2}))
    mode_remboursement = forms.ChoiceField(
        label="Mode de remboursement",
        choices=RetourVente.MODES_REMBOURSEMENT, initial="aucun")
    montant_rembourse = forms.DecimalField(
        label="Montant remboursé", required=False, min_value=0,
        max_digits=12, decimal_places=2,
        help_text="Laissez vide pour rembourser le maximum autorisé "
                  "(trop-perçu après retour).")

    def __init__(self, *args, vente, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)
        self.vente = vente
        self.lignes_champs = []
        for ligne in vente.lignes.select_related("medicament", "lot"):
            restante = ligne.quantite_restante
            if restante <= 0:
                continue
            nom_qte = f"quantite_{ligne.pk}"
            nom_stock = f"stock_{ligne.pk}"
            self.fields[nom_qte] = forms.IntegerField(
                min_value=0, max_value=restante, initial=0, required=False,
                widget=forms.NumberInput(attrs={
                    "class": "form-control form-control-sm", "min": 0,
                    "max": restante}))
            self.fields[nom_stock] = forms.BooleanField(
                required=False,
                widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
            self.lignes_champs.append({
                "ligne": ligne, "restante": restante,
                "quantite": self[nom_qte], "stock": self[nom_stock]})

    def clean(self):
        donnees = super().clean()
        if not any((donnees.get(f"quantite_{c['ligne'].pk}") or 0) > 0
                   for c in self.lignes_champs):
            raise forms.ValidationError(
                "Indiquez au moins une quantité à retourner.")
        return donnees

    def lignes_demandees(self):
        resultat = []
        for champ in self.lignes_champs:
            ligne = champ["ligne"]
            quantite = self.cleaned_data.get(f"quantite_{ligne.pk}") or 0
            remettre = self.cleaned_data.get(f"stock_{ligne.pk}", False)
            resultat.append((ligne, quantite, remettre))
        return resultat


class AnnulationForm(forms.Form):
    motif = forms.CharField(label="Motif de l'annulation",
                            widget=forms.Textarea(attrs={"rows": 2}))
    mode_remboursement = forms.ChoiceField(
        label="Mode de remboursement",
        choices=RetourVente.MODES_REMBOURSEMENT, initial="aucun")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        appliquer_bootstrap(self)