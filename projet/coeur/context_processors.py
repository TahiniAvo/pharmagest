from django.conf import settings


def parametres_pharmacie(request):
    return {
        "PHARMACIE_NOM": settings.PHARMACIE_NOM,
        "PHARMACIE_ADRESSE": settings.PHARMACIE_ADRESSE,
        "PHARMACIE_TELEPHONE": settings.PHARMACIE_TELEPHONE,
        "DEVISE": settings.DEVISE,
    }