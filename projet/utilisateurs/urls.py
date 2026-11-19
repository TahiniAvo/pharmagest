from django.contrib.auth import views as vues_auth
from django.urls import path, reverse_lazy

from . import views

app_name = "utilisateurs"

FORMULAIRE = "utilisateurs/formulaire_auth.html"
MESSAGE = "utilisateurs/message_auth.html"

urlpatterns = [
                         
    path("", views.liste_utilisateurs, name="liste"),
    path("nouveau/", views.creer_utilisateur, name="creer"),
    path("<int:pk>/modifier/", views.modifier_utilisateur, name="modifier"),
    path("<int:pk>/activation/", views.basculer_activation, name="basculer_activation"),

                                                      
    path("connexion/", vues_auth.LoginView.as_view(
        template_name="registration/login.html", redirect_authenticated_user=True,
        extra_context={"titre": "Connexion", "bouton": "Se connecter", "lien_oubli": True},
    ), name="connexion"),
    path("deconnexion/", vues_auth.LogoutView.as_view(), name="deconnexion"),

                                
    path("mot-de-passe/", vues_auth.PasswordChangeView.as_view(
        template_name=FORMULAIRE, success_url=reverse_lazy("utilisateurs:mot_de_passe_modifie"),
        extra_context={"titre": "Changer le mot de passe", "bouton": "Enregistrer"},
    ), name="mot_de_passe"),
    path("mot-de-passe/modifie/", vues_auth.PasswordChangeDoneView.as_view(
        template_name=MESSAGE,
        extra_context={"titre": "Mot de passe modifié", "texte": "Votre mot de passe a bien été modifié."},
    ), name="mot_de_passe_modifie"),

                                           
    path("reinitialisation/", vues_auth.PasswordResetView.as_view(
        template_name=FORMULAIRE,
        email_template_name="utilisateurs/email_reinitialisation.txt",
        subject_template_name="utilisateurs/sujet_reinitialisation.txt",
        success_url=reverse_lazy("utilisateurs:reinitialisation_envoyee"),
        extra_context={"titre": "Mot de passe oublié", "bouton": "Envoyer le lien"},
    ), name="reinitialisation"),
    path("reinitialisation/envoyee/", vues_auth.PasswordResetDoneView.as_view(
        template_name=MESSAGE,
        extra_context={"titre": "E-mail envoyé",
                       "texte": "Si l'adresse correspond à un compte actif, un lien de réinitialisation vient d'être envoyé."},
    ), name="reinitialisation_envoyee"),
    path("reinitialisation/<uidb64>/<token>/", vues_auth.PasswordResetConfirmView.as_view(
        template_name=FORMULAIRE, success_url=reverse_lazy("utilisateurs:reinitialisation_terminee"),
        extra_context={"titre": "Nouveau mot de passe", "bouton": "Valider"},
    ), name="reinitialisation_confirmation"),
    path("reinitialisation/terminee/", vues_auth.PasswordResetCompleteView.as_view(
        template_name=MESSAGE,
        extra_context={"titre": "Mot de passe réinitialisé",
                       "texte": "Votre mot de passe a été réinitialisé. Vous pouvez vous connecter.", "lien_connexion": True},
    ), name="reinitialisation_terminee"),
]