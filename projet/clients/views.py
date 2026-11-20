from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from coeur.models import enregistrer_audit
from stock.outils import acces, paginer
from ventes.models import Vente
from .forms import ClientForm
from .models import Client


@acces("clients.view_client")
def liste_clients(requete):
    q = requete.GET.get("q", "").strip()
    clients = Client.objects.order_by("nom")
    if q:
        clients = clients.filter(Q(nom__icontains=q) | Q(telephone__icontains=q))
    page, parametres = paginer(requete, clients)
    return render(requete, "clients/liste.html", {"page": page, "parametres": parametres, "q": q})


@acces("clients.view_client")
def detail_client(requete, pk):
    client = get_object_or_404(Client, pk=pk)
    ventes = Vente.objects.filter(client=client).order_by("-id")[:50]
    return render(requete, "clients/detail.html", {"client": client, "ventes": ventes})


@acces("clients.add_client")
def creer_client(requete):
    if requete.method == "POST":
        formulaire = ClientForm(requete.POST)
        if formulaire.is_valid():
            client = formulaire.save()
            enregistrer_audit(requete.user, "Création de client", str(client))
            messages.success(requete, "Le client a été ajouté.")
            return redirect("clients:detail", pk=client.pk)
    else:
        formulaire = ClientForm(initial={"actif": True})
    return render(requete, "clients/formulaire.html",
                  {"form": formulaire, "titre_page": "Nouveau client"})


@acces("clients.change_client")
def modifier_client(requete, pk):
    client = get_object_or_404(Client, pk=pk)
    if requete.method == "POST":
        formulaire = ClientForm(requete.POST, instance=client)
        if formulaire.is_valid():
            formulaire.save()
            enregistrer_audit(requete.user, "Modification de client", str(client))
            messages.success(requete, "Le client a été modifié.")
            return redirect("clients:detail", pk=pk)
    else:
        formulaire = ClientForm(instance=client)
    return render(requete, "clients/formulaire.html",
                  {"form": formulaire, "titre_page": f"Modifier : {client.nom}"})


@acces("clients.change_client")
@require_POST
def basculer_client(requete, pk):
    client = get_object_or_404(Client, pk=pk)
    client.actif = not client.actif
    client.save(update_fields=["actif"])
    etat = "activé" if client.actif else "désactivé"
    enregistrer_audit(requete.user, "Statut de client", f"{client} {etat}")
    messages.success(requete, f"Le compte client a été {etat}.")
    return redirect("clients:detail", pk=pk)


@acces("clients.delete_client")
@require_POST
def supprimer_client(requete, pk):
    client = get_object_or_404(Client, pk=pk)
    if Vente.objects.filter(client=client).exists():
        messages.error(requete, "Ce client a un historique de ventes : désactivez son compte.")
        return redirect("clients:detail", pk=pk)
    nom = str(client)
    client.delete()
    enregistrer_audit(requete.user, "Suppression de client", nom)
    messages.success(requete, "Le client a été supprimé.")
    return redirect("clients:liste")