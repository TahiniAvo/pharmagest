from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from coeur.models import ModeleNumerote
from fournisseurs.models import Fournisseur
from medicaments.models import Medicament
from stock.models import LotStock


class CommandeAchat(ModeleNumerote):

    PREFIXE = "CMD"

    BROUILLON = "brouillon"
    COMMANDEE = "commandee"
    PARTIELLE = "partielle"
    RECUE = "recue"
    ANNULEE = "annulee"
    STATUTS = [
        (BROUILLON, "Brouillon"),
        (COMMANDEE, "Commandée"),
        (PARTIELLE, "Partiellement réceptionnée"),
        (RECUE, "Entièrement réceptionnée"),
        (ANNULEE, "Annulée"),
    ]

    fournisseur = models.ForeignKey(Fournisseur, on_delete=models.PROTECT, related_name="commandes",
                                    verbose_name="fournisseur")
    statut = models.CharField("statut", max_length=20, choices=STATUTS, default=BROUILLON)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="commandes_creees", verbose_name="créée par")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="commandes_validees", verbose_name="validée par")
    date_creation = models.DateTimeField("date de création", auto_now_add=True)
    date_commande = models.DateTimeField("date de validation de la commande", null=True, blank=True)
    note = models.TextField("note", blank=True)

    class Meta:
        verbose_name = "commande d'achat"
        verbose_name_plural = "commandes d'achat"
        ordering = ["-date_creation"]
        permissions = [
            ("valider_commande", "Peut valider une commande d'achat"),
            ("annuler_commande", "Peut annuler une commande d'achat"),
        ]

    @property
    def montant_total(self):
        return sum((ligne.sous_total for ligne in self.lignes.all()), Decimal("0"))


class LigneAchat(models.Model):

    commande = models.ForeignKey(CommandeAchat, on_delete=models.CASCADE, related_name="lignes",
                                 verbose_name="commande")
    medicament = models.ForeignKey(Medicament, on_delete=models.PROTECT, related_name="lignes_achat",
                                   verbose_name="médicament")
    quantite_commandee = models.PositiveIntegerField("quantité commandée", validators=[MinValueValidator(1)])
    quantite_recue = models.PositiveIntegerField("quantité déjà reçue", default=0)
    prix_achat_unitaire = models.DecimalField("prix d'achat unitaire", max_digits=12, decimal_places=2,
                                              validators=[MinValueValidator(Decimal("0"))])

    class Meta:
        verbose_name = "ligne d'achat"
        verbose_name_plural = "lignes d'achat"
        constraints = [
            models.UniqueConstraint(fields=["commande", "medicament"], name="ligne_achat_unique_par_commande"),
        ]

    @property
    def sous_total(self):
        return self.quantite_commandee * self.prix_achat_unitaire

    @property
    def quantite_a_recevoir(self):
        return self.quantite_commandee - self.quantite_recue

    def __str__(self):
        return f"{self.medicament} × {self.quantite_commandee}"


class ReceptionAchat(ModeleNumerote):

    PREFIXE = "REC"

    commande = models.ForeignKey(CommandeAchat, on_delete=models.PROTECT, related_name="receptions",
                                 verbose_name="commande")
    recu_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="receptions", verbose_name="reçue par")
    date_reception = models.DateTimeField("date de réception", auto_now_add=True)
    note = models.TextField("note", blank=True)

    class Meta:
        verbose_name = "réception d'achat"
        verbose_name_plural = "réceptions d'achat"
        ordering = ["-date_reception"]


class LigneReception(models.Model):

    reception = models.ForeignKey(ReceptionAchat, on_delete=models.CASCADE, related_name="lignes",
                                  verbose_name="réception")
    ligne_achat = models.ForeignKey(LigneAchat, on_delete=models.PROTECT, related_name="lignes_reception",
                                    verbose_name="ligne de commande")
    lot = models.ForeignKey(LotStock, on_delete=models.PROTECT, related_name="lignes_reception",
                            verbose_name="lot")
    quantite_recue = models.PositiveIntegerField("quantité reçue", validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = "ligne de réception"
        verbose_name_plural = "lignes de réception"