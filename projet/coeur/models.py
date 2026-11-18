from django.conf import settings
from django.db import models
from django.utils import timezone

from .exceptions import ErreurMetier


class ModeleNumerote(models.Model):

    PREFIXE = "DOC"

    numero = models.CharField("numéro", max_length=30, unique=True, null=True, blank=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        creation = self.pk is None
        super().save(*args, **kwargs)
        if creation and not self.numero:
            self.numero = f"{self.PREFIXE}-{timezone.now().year}-{self.pk:06d}"
            super().save(update_fields=["numero"])

    def delete(self, *args, **kwargs):
        if getattr(self, "statut", None) != "brouillon":
            raise ErreurMetier("Ce document ne peut pas être supprimé : l'historique doit être conservé.")
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.numero or "Brouillon sans numéro"


class JournalAudit(models.Model):

    CONNEXION = "connexion"
    DECONNEXION = "deconnexion"
    CREATION = "creation"
    MODIFICATION = "modification"
    ARCHIVAGE = "archivage"
    VALIDATION = "validation"
    ANNULATION = "annulation"
    STOCK = "stock"
    AUTRE = "autre"
    ACTIONS = [
        (CONNEXION, "Connexion"),
        (DECONNEXION, "Déconnexion"),
        (CREATION, "Création"),
        (MODIFICATION, "Modification"),
        (ARCHIVAGE, "Archivage"),
        (VALIDATION, "Validation"),
        (ANNULATION, "Annulation"),
        (STOCK, "Opération de stock"),
        (AUTRE, "Autre"),
    ]

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="actions_journal", verbose_name="utilisateur",
    )
    action = models.CharField("action", max_length=20, choices=ACTIONS)
    modele = models.CharField("modèle concerné", max_length=100, blank=True)
    objet_id = models.CharField("identifiant de l'objet", max_length=50, blank=True)
    description = models.TextField("description", blank=True)
    adresse_ip = models.GenericIPAddressField("adresse IP", null=True, blank=True)
    date_action = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"
        ordering = ["-date_action"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ErreurMetier("Une entrée du journal d'audit ne peut pas être modifiée.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ErreurMetier("Une entrée du journal d'audit ne peut pas être supprimée.")

    def __str__(self):
        return f"{self.date_action:%d/%m/%Y %H:%M} – {self.get_action_display()}"


def enregistrer_audit(utilisateur, action, objet=None, description="", requete=None):
    if isinstance(objet, str):
        description, objet = objet, None
    if utilisateur is not None and not utilisateur.is_authenticated:
        utilisateur = None
    adresse_ip = requete.META.get("REMOTE_ADDR") if requete is not None else None
    return JournalAudit.objects.create(
        utilisateur=utilisateur,
        action=action,
        modele=objet._meta.label if objet is not None else "",
        objet_id=str(objet.pk) if objet is not None else "",
        description=description,
        adresse_ip=adresse_ip,
    )