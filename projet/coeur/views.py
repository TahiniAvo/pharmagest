from django.conf import settings
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render

from .models import JournalAudit


@login_required
def accueil(request):
    return redirect("rapports:tableau_de_bord")


@login_required
@permission_required("coeur.view_journalaudit", raise_exception=True)
def journal_audit(request):
    entrees = JournalAudit.objects.select_related("utilisateur")
    page = Paginator(entrees, settings.LIGNES_PAR_PAGE).get_page(request.GET.get("page"))
    return render(request, "coeur/journal_audit.html", {"page": page})