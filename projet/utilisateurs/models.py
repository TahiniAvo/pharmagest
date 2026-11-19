from django.contrib.auth.models import AbstractUser
from django.db import models


class Utilisateur(AbstractUser):

    email = models.EmailField("adresse e-mail", unique=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        ordering = ["username"]
        permissions = [
            ("voir_tableau_de_bord", "Peut voir le tableau de bord"),
            ("voir_statistiques", "Peut voir les statistiques et les recettes"),
            ("voir_rapports", "Peut générer les rapports PDF"),
        ]

    @property
    def roles(self):
        return [groupe.name for groupe in self.groups.all()]

    def __str__(self):
        return self.get_full_name() or self.username