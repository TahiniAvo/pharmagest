from decimal import Decimal

from achats import services as services_achats
from medicaments.models import Medicament

                                                                                     
CHAMP_DATE_COMMANDE = "date_commande"


def nombre_medicaments_actifs():
    return Medicament.objects.filter(actif=True).count()


def date_commande(commande):
    return getattr(commande, CHAMP_DATE_COMMANDE)


def achats_de_la_periode(debut, fin):
    commandes = (
        services_achats.commandes_avec_total()
        .exclude(statut=services_achats.ANNULEE)
        .filter(**{
            CHAMP_DATE_COMMANDE + "__date__gte": debut,
            CHAMP_DATE_COMMANDE + "__date__lte": fin,
        })
        .select_related("fournisseur")
        .order_by(CHAMP_DATE_COMMANDE)
    )
    total_commande = sum((c.total_calcule or Decimal("0") for c in commandes), Decimal("0"))
    total_recu = sum((c.recu_calcule or Decimal("0") for c in commandes), Decimal("0"))
    return commandes, total_commande, total_recu