import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from coeur.exceptions import ErreurMetier

ZERO = Decimal("0")
CENTIMES = Decimal("0.01")


def somme(queryset, champ):
    return queryset.aggregate(total=Sum(champ))["total"] or ZERO


class NumeroAuto(models.Model):

    PREFIXE = "DOC"

    numero = models.CharField("Numéro", max_length=30, unique=True,
                              null=True, blank=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        premiere_fois = self.pk is None
        super().save(*args, **kwargs)
        if premiere_fois and not self.numero:
            self.numero = f"{self.PREFIXE}-{timezone.now().year}-{self.pk:06d}"
            super().save(update_fields=["numero"])


class Vente(NumeroAuto):

    PREFIXE = "VEN"

    VALIDEE = "validee"
    PARTIELLEMENT_RETOURNEE = "partiellement_retournee"
    RETOURNEE = "retournee"
    STATUTS = [
        (VALIDEE, "Validée"),
        (PARTIELLEMENT_RETOURNEE, "Partiellement retournée"),
        (RETOURNEE, "Retournée / annulée"),
    ]

    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT,
                               null=True, blank=True, related_name="ventes",
                               verbose_name="Client")
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL,
                                    on_delete=models.PROTECT,
                                    related_name="ventes",
                                    verbose_name="Vendeur")
    date_vente = models.DateTimeField("Date de la vente", auto_now_add=True)
    statut = models.CharField("Statut", max_length=30, choices=STATUTS,
                              default=VALIDEE)
    total = models.DecimalField("Total", max_digits=12, decimal_places=2,
                                default=ZERO)
                                                                           
                                                                           
    cle_unicite = models.UUIDField("Clé anti-doublon", unique=True,
                                   editable=False, default=uuid.uuid4)

    class Meta:
        ordering = ["-date_vente"]
        verbose_name = "vente"
        verbose_name_plural = "ventes"
        permissions = [("annuler_vente", "Peut annuler une vente")]

    def __str__(self):
        return self.numero or f"Vente #{self.pk}"

    def delete(self, *args, **kwargs):
        raise ErreurMetier("Une vente ne peut pas être supprimée.")

                                                         
    @property
    def montant_total(self):
        return self.total

    @property
    def total_retourne(self):
        return somme(self.retours.all(), "montant_total")

    @property
    def total_rembourse(self):
        return somme(self.retours.all(), "montant_rembourse")

    @property
    def total_net(self):
        return self.total - self.total_retourne

    @property
    def total_paye(self):
        return somme(self.paiements.filter(statut=Paiement.CONFIRME), "montant")

    @property
    def total_attente(self):
        return somme(self.paiements.filter(statut=Paiement.EN_ATTENTE), "montant")

    @property
    def paye_net(self):
        return self.total_paye - self.total_rembourse

    @property
    def reste_a_payer(self):
        reste = self.total_net - self.paye_net - self.total_attente
        return max(reste, ZERO)

    @property
    def statut_paiement(self):
        if self.paye_net >= self.total_net:
            return ("Payée", "success")
        if self.paye_net > 0:
            return ("Partiellement payée", "warning")
        if self.total_attente > 0:
            return ("Paiement en attente", "info")
        return ("Impayée", "danger")


class LigneVente(models.Model):

    vente = models.ForeignKey(Vente, on_delete=models.PROTECT,
                              related_name="lignes")
    medicament = models.ForeignKey("medicaments.Medicament",
                                   on_delete=models.PROTECT,
                                   related_name="lignes_vente")
    lot = models.ForeignKey("stock.LotStock", on_delete=models.PROTECT,
                            related_name="lignes_vente")
    quantite = models.PositiveIntegerField(
        "Quantité", validators=[MinValueValidator(1)])
                                                                      
    prix_unitaire = models.DecimalField("Prix unitaire appliqué",
                                        max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = "ligne de vente"
        verbose_name_plural = "lignes de vente"

    def __str__(self):
        return f"{self.medicament} x {self.quantite}"

    @property
    def sous_total(self):
        return (self.prix_unitaire * self.quantite).quantize(CENTIMES)

    @property
    def quantite_retournee(self):
        return self.lignes_retour.aggregate(t=Sum("quantite"))["t"] or 0

    @property
    def quantite_restante(self):
        return self.quantite - self.quantite_retournee


class Paiement(models.Model):

    ESPECES = "especes"
    MOBILE_MONEY = "mobile_money"
    CARTE = "carte"
    AUTRE = "autre"
    MODES = [
        (ESPECES, "Espèces"),
        (MOBILE_MONEY, "Mobile money"),
        (CARTE, "Carte bancaire"),
        (AUTRE, "Autre moyen autorisé (chèque, virement...)"),
    ]
                                                                              
    MODES_A_VERIFIER = (MOBILE_MONEY, CARTE, AUTRE)

    EN_ATTENTE = "en_attente"
    CONFIRME = "confirme"
    ECHOUE = "echoue"
    STATUTS = [
        (EN_ATTENTE, "En attente de vérification"),
        (CONFIRME, "Confirmé"),
        (ECHOUE, "Échoué / refusé"),
    ]

    vente = models.ForeignKey(Vente, on_delete=models.PROTECT,
                              related_name="paiements")
    mode = models.CharField("Mode de paiement", max_length=20, choices=MODES)
    montant = models.DecimalField("Montant", max_digits=12, decimal_places=2)
    statut = models.CharField("Statut", max_length=20, choices=STATUTS,
                              default=EN_ATTENTE)
    reference_transaction = models.CharField("Référence de transaction",
                                             max_length=100, blank=True)
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL,
                                    on_delete=models.PROTECT,
                                    related_name="paiements_enregistres",
                                    verbose_name="Enregistré par")
    date_paiement = models.DateTimeField("Date d'enregistrement",
                                         auto_now_add=True)
    confirme_par = models.ForeignKey(settings.AUTH_USER_MODEL,
                                     on_delete=models.PROTECT, null=True,
                                     blank=True,
                                     related_name="paiements_confirmes",
                                     verbose_name="Confirmé par")
    date_confirmation = models.DateTimeField("Date de confirmation",
                                             null=True, blank=True)

    class Meta:
        ordering = ["date_paiement"]
        verbose_name = "paiement"
        verbose_name_plural = "paiements"

    def __str__(self):
        return f"{self.get_mode_display()} {self.montant} ({self.get_statut_display()})"


class RetourVente(NumeroAuto):

    PREFIXE = "RET"

    TYPE_RETOUR = "retour"
    TYPE_ANNULATION = "annulation"
    TYPES = [(TYPE_RETOUR, "Retour"), (TYPE_ANNULATION, "Annulation")]

    MODES_REMBOURSEMENT = [
        ("aucun", "Aucun remboursement"),
        ("especes", "Espèces"),
        ("mobile_money", "Mobile money"),
        ("autre", "Autre moyen"),
    ]

    vente = models.ForeignKey(Vente, on_delete=models.PROTECT,
                              related_name="retours")
    type_retour = models.CharField("Type", max_length=20, choices=TYPES,
                                   default=TYPE_RETOUR)
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL,
                                    on_delete=models.PROTECT,
                                    related_name="retours_ventes",
                                    verbose_name="Responsable")
    date_retour = models.DateTimeField("Date du retour", auto_now_add=True)
    motif = models.TextField("Motif")
    montant_total = models.DecimalField("Valeur des articles retournés",
                                        max_digits=12, decimal_places=2,
                                        default=ZERO)
    mode_remboursement = models.CharField("Mode de remboursement",
                                          max_length=20,
                                          choices=MODES_REMBOURSEMENT,
                                          default="aucun")
    montant_rembourse = models.DecimalField("Montant remboursé",
                                            max_digits=12, decimal_places=2,
                                            default=ZERO)

    class Meta:
        ordering = ["-date_retour"]
        verbose_name = "retour de vente"
        verbose_name_plural = "retours de vente"

    def __str__(self):
        return self.numero or f"Retour #{self.pk}"


class LigneRetour(models.Model):

    retour = models.ForeignKey(RetourVente, on_delete=models.PROTECT,
                               related_name="lignes")
    ligne_vente = models.ForeignKey(LigneVente, on_delete=models.PROTECT,
                                    related_name="lignes_retour")
    quantite = models.PositiveIntegerField(
        "Quantité retournée", validators=[MinValueValidator(1)])
    prix_unitaire = models.DecimalField("Prix unitaire", max_digits=10,
                                        decimal_places=2)
    remis_en_stock = models.BooleanField("Remis en stock", default=False)

    class Meta:
        verbose_name = "ligne de retour"
        verbose_name_plural = "lignes de retour"

    @property
    def sous_total(self):
        return (self.prix_unitaire * self.quantite).quantize(CENTIMES)