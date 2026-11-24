from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from coeur.exceptions import ErreurMetier
from medicaments.models import Medicament


class LotQuerySet(models.QuerySet):

    def en_stock(self):
        return self.filter(quantite_restante__gt=0)

    def vendables(self):
        return self.filter(
            bloque=False, quantite_restante__gt=0,
            date_peremption__gte=timezone.localdate(), medicament__actif=True,
        )

    def perimes(self):
        return self.filter(quantite_restante__gt=0, date_peremption__lt=timezone.localdate())

    def proches_peremption(self, jours=None):
        jours = jours if jours is not None else settings.JOURS_ALERTE_PEREMPTION
        aujourdhui = timezone.localdate()
        return self.filter(quantite_restante__gt=0, date_peremption__gte=aujourdhui,
                           date_peremption__lte=aujourdhui + timedelta(days=jours))


class LotStock(models.Model):

    medicament = models.ForeignKey(Medicament, on_delete=models.PROTECT, related_name="lots",
                                   verbose_name="médicament")
    numero_lot = models.CharField("numéro de lot", max_length=50)
    date_peremption = models.DateField("date de péremption")
    quantite_recue = models.PositiveIntegerField("quantité reçue", default=0)
    quantite_restante = models.PositiveIntegerField("quantité restante", default=0)
    bloque = models.BooleanField("bloqué", default=False)
    motif_blocage = models.CharField("motif du blocage", max_length=255, blank=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    objects = LotQuerySet.as_manager()

    class Meta:
        verbose_name = "lot de stock"
        verbose_name_plural = "lots de stock"
        ordering = ["date_peremption", "id"]
        permissions = [("bloquer_lot", "Peut bloquer ou débloquer un lot")]
        constraints = [
            models.UniqueConstraint(fields=["medicament", "numero_lot"], name="lot_unique_par_medicament"),
        ]

    @property
    def est_perime(self):
        return self.date_peremption < timezone.localdate()

    @property
    def jours_avant_peremption(self):
        return (self.date_peremption - timezone.localdate()).days

    @property
    def est_proche_peremption(self):
        return not self.est_perime and self.jours_avant_peremption <= settings.JOURS_ALERTE_PEREMPTION

    @property
    def est_vendable(self):
        return (not self.bloque and self.quantite_restante > 0
                and not self.est_perime and self.medicament.actif)

    def __str__(self):
        return f"{self.medicament.nom_commercial} – lot {self.numero_lot}"


class MouvementStock(models.Model):

    RECEPTION = "entree_achat"
    VENTE = "sortie_vente"
    RETOUR = "retour_vente"
    CORRECTION = "correction"
    PERTE = "perte"
    TYPES = [
        (RECEPTION, "Réception d'achat"),
        (VENTE, "Vente"),
        (RETOUR, "Retour client"),
        (CORRECTION, "Correction d'inventaire"),
        (PERTE, "Perte ou destruction"),
    ]

    lot = models.ForeignKey(LotStock, on_delete=models.PROTECT, related_name="mouvements", verbose_name="lot")
    type_mouvement = models.CharField("type", max_length=20, choices=TYPES)
    quantite = models.IntegerField("quantité (signée)")
    quantite_lot_apres = models.PositiveIntegerField("quantité du lot après le mouvement")
    reference = models.CharField("référence du document", max_length=30, blank=True,
                                 help_text="Numéro du document source, par exemple VEN-2026-000012.")
    motif = models.CharField("motif", max_length=255, blank=True)
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="mouvements_stock", verbose_name="utilisateur")
    date_mouvement = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        verbose_name = "mouvement de stock"
        verbose_name_plural = "mouvements de stock"
        ordering = ["-date_mouvement", "-id"]
        permissions = [("corriger_stock", "Peut corriger le stock (inventaire)")]
        constraints = [
            models.CheckConstraint(condition=~Q(quantite=0), name="mouvement_quantite_non_nulle"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ErreurMetier("Un mouvement de stock ne peut pas être modifié.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ErreurMetier("Un mouvement de stock ne peut pas être supprimé.")

    def __str__(self):
        return f"{self.get_type_mouvement_display()} {self.quantite:+d} – {self.lot}"