from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Utilisateur


class UtilisateurCreationForm(UserCreationForm):

    class Meta(UserCreationForm.Meta):
        model = Utilisateur
        fields = ("username", "first_name", "last_name", "email", "telephone", "groups")
        labels = {"groups": "Rôles"}
        widgets = {"groups": forms.CheckboxSelectMultiple}


class UtilisateurModificationForm(forms.ModelForm):

    class Meta:
        model = Utilisateur
        fields = ("first_name", "last_name", "email", "telephone", "groups", "is_active")
        labels = {"groups": "Rôles", "is_active": "Compte actif"}
        widgets = {"groups": forms.CheckboxSelectMultiple}