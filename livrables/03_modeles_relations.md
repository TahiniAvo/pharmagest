# 3. Modèles et relations

Les modèles principaux sont :

- medicaments/models.py : catégorie et médicament ;
- stock/models.py : lot et mouvement ;
- achats/models.py : commande, ligne d'achat et réception ;
- ventes/models.py : vente, ligne, paiement et retour ;
- fournisseurs/models.py ;
- clients/models.py ;
- utilisateurs/models.py.

Une catégorie contient plusieurs médicaments. Un médicament peut avoir plusieurs lots. Une commande contient plusieurs lignes et peut avoir plusieurs réceptions. Une vente contient plusieurs lignes, paiements et retours.

Les relations sont protégées pour ne pas supprimer les données qui sont déjà utilisées dans l'historique. Les mouvements de stock ne peuvent pas être modifiés ou supprimés.

## Fichier `medicaments/models.py`

```python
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
```

## Fichier `stock/models.py`

```python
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
```

## Fichier `achats/models.py`

```python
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
```

## Fichier `ventes/models.py`

```python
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
```

## Fichier `fournisseurs/models.py`

```python
from django.db import models


class Fournisseur(models.Model):

    nom = models.CharField("nom ou raison sociale", max_length=150, unique=True)
    adresse = models.CharField("adresse", max_length=255, blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    email = models.EmailField("adresse e-mail", blank=True)
    numero_fiscal = models.CharField("numéro fiscal (NIF/STAT)", max_length=50, blank=True)
    contact_principal = models.CharField("contact principal", max_length=100, blank=True)
    actif = models.BooleanField("actif", default=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "fournisseur"
        verbose_name_plural = "fournisseurs"
        ordering = ["nom"]

    def __str__(self):
        return self.nom
```

## Fichier `clients/models.py`

```python
from django.db import models


class Client(models.Model):

    nom = models.CharField("nom", max_length=150)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    adresse = models.CharField("adresse", max_length=255, blank=True)
    actif = models.BooleanField("actif", default=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "client"
        verbose_name_plural = "clients"
        ordering = ["nom"]

    def __str__(self):
        return self.nom
```

## Fichier `utilisateurs/models.py`

```python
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
```

## Fichier `medicaments/models.py`

```python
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
```

## Fichier `stock/models.py`

```python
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
```

## Fichier `achats/models.py`

```python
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
```

## Fichier `ventes/models.py`

```python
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
```

## Fichier `fournisseurs/models.py`

```python
from django.db import models


class Fournisseur(models.Model):

    nom = models.CharField("nom ou raison sociale", max_length=150, unique=True)
    adresse = models.CharField("adresse", max_length=255, blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    email = models.EmailField("adresse e-mail", blank=True)
    numero_fiscal = models.CharField("numéro fiscal (NIF/STAT)", max_length=50, blank=True)
    contact_principal = models.CharField("contact principal", max_length=100, blank=True)
    actif = models.BooleanField("actif", default=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "fournisseur"
        verbose_name_plural = "fournisseurs"
        ordering = ["nom"]

    def __str__(self):
        return self.nom
```

## Fichier `clients/models.py`

```python
from django.db import models


class Client(models.Model):

    nom = models.CharField("nom", max_length=150)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    adresse = models.CharField("adresse", max_length=255, blank=True)
    actif = models.BooleanField("actif", default=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "client"
        verbose_name_plural = "clients"
        ordering = ["nom"]

    def __str__(self):
        return self.nom
```

## Fichier `utilisateurs/models.py`

```python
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
```

## Fichier `medicaments/models.py`

```python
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
```

## Fichier `stock/models.py`

```python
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
```

## Fichier `achats/models.py`

```python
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
```

## Fichier `ventes/models.py`

```python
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
```

## Fichier `fournisseurs/models.py`

```python
from django.db import models


class Fournisseur(models.Model):

    nom = models.CharField("nom ou raison sociale", max_length=150, unique=True)
    adresse = models.CharField("adresse", max_length=255, blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    email = models.EmailField("adresse e-mail", blank=True)
    numero_fiscal = models.CharField("numéro fiscal (NIF/STAT)", max_length=50, blank=True)
    contact_principal = models.CharField("contact principal", max_length=100, blank=True)
    actif = models.BooleanField("actif", default=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "fournisseur"
        verbose_name_plural = "fournisseurs"
        ordering = ["nom"]

    def __str__(self):
        return self.nom
```

## Fichier `clients/models.py`

```python
from django.db import models


class Client(models.Model):

    nom = models.CharField("nom", max_length=150)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    adresse = models.CharField("adresse", max_length=255, blank=True)
    actif = models.BooleanField("actif", default=True)
    date_creation = models.DateTimeField("date de création", auto_now_add=True)

    class Meta:
        verbose_name = "client"
        verbose_name_plural = "clients"
        ordering = ["nom"]

    def __str__(self):
        return self.nom
```

## Fichier `utilisateurs/models.py`

```python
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
```
