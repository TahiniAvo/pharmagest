from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from coeur.audit import enregistrer_audit
from coeur.models import JournalAudit


@receiver(user_logged_in)
def tracer_connexion(sender, request, user, **kwargs):
    enregistrer_audit(user, JournalAudit.CONNEXION, objet=user, description="Connexion réussie.", requete=request)


@receiver(user_logged_out)
def tracer_deconnexion(sender, request, user, **kwargs):
    if user is not None:
        enregistrer_audit(user, JournalAudit.DECONNEXION, objet=user, description="Déconnexion.", requete=request)