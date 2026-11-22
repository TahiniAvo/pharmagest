from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Sum


def valider_taille_image(fichier):
    if fichier.size > 2 * 1024 * 1024:
        raise ValidationError("L'image ne doit pas dépasser 2 Mo.")


class Categorie(models.Model):

    nom = models.CharField("nom", max_length=100, unique=True)
    description = models.TextField("description", blank=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "catégorie"
        verbose_name_plural = "catégories"
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class Medicament(models.Model):

    FORMES = [
        ("comprime", "Comprimé"),
        ("gelule", "Gélule"),
        ("sirop", "Sirop"),
        ("injectable", "Solution injectable"),
        ("pommade", "Pommade ou crème"),
        ("suppositoire", "Suppositoire"),
        ("collyre", "Collyre"),
        ("poudre", "Poudre ou sachet"),
        ("autre", "Autre"),
    ]

    nom_commercial = models.CharField("nom commercial", max_length=150)
    denomination_generique = models.CharField("dénomination générique", max_length=150, blank=True)
    categorie = models.ForeignKey(Categorie, on_delete=models.PROTECT, related_name="medicaments",
                                  verbose_name="catégorie")
    forme = models.CharField("forme pharmaceutique", max_length=20, choices=FORMES)
    dosage = models.CharField("dosage", max_length=50, blank=True, help_text="Exemple : 500 mg")
    laboratoire = models.CharField("laboratoire", max_length=100, blank=True)
    code_barres = models.CharField("code-barres", max_length=50, unique=True, null=True, blank=True)
    photo = models.ImageField(
        "photo", upload_to="medicaments/", blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), valider_taille_image],
    )
    prix_achat = models.DecimalField("prix d'achat", max_digits=12, decimal_places=2,
                                     validators=[MinValueValidator(Decimal("0"))])
    prix_vente = models.DecimalField("prix de vente", max_digits=12, decimal_places=2,
                                     validators=[MinValueValidator(Decimal("0"))])
    seuil_alerte = models.PositiveIntegerField("seuil d'alerte", default=10)
    actif = models.BooleanField("actif", default=True, help_text="Décoché = médicament archivé.")
    date_creation = models.DateTimeField("date de création", auto_now_add=True)
    date_modification = models.DateTimeField("dernière modification", auto_now=True)

    class Meta:
        verbose_name = "médicament"
        verbose_name_plural = "médicaments"
        ordering = ["nom_commercial"]
        permissions = [("archiver_medicament", "Peut archiver un médicament")]
        constraints = [
            models.CheckConstraint(condition=Q(prix_achat__gte=0), name="medicament_prix_achat_positif"),
            models.CheckConstraint(condition=Q(prix_vente__gte=0), name="medicament_prix_vente_positif"),
        ]

    def save(self, *args, **kwargs):
                                                                                      
        self.code_barres = self.code_barres or None
        super().save(*args, **kwargs)

    @property
    def stock_total(self):
        return self.lots.aggregate(total=Sum("quantite_restante"))["total"] or 0

    @property
    def stock_vendable(self):
        return self.lots.vendables().aggregate(total=Sum("quantite_restante"))["total"] or 0

    @property
    def est_en_rupture(self):
        return self.stock_vendable == 0

    @property
    def est_stock_faible(self):
        return 0 < self.stock_vendable <= self.seuil_alerte

    def __str__(self):
        return f"{self.nom_commercial} {self.dosage}".strip()