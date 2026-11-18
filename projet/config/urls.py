from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Administration PharmaGest"
admin.site.site_title = "PharmaGest"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("coeur.urls")),
    path("utilisateurs/", include("utilisateurs.urls")),
    path("medicaments/", include("medicaments.urls")),
    path("fournisseurs/", include("fournisseurs.urls")),
    path("clients/", include("clients.urls")),
    path("stock/", include("stock.urls")),
    path("achats/", include("achats.urls")),
    path("ventes/", include("ventes.urls")),
    path("rapports/", include("rapports.urls")),
]

                                                                 
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)