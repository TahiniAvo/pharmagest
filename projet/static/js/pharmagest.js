
document.addEventListener("DOMContentLoaded", function () {
  var elementModal = document.getElementById("modalConfirmation");
  var modal = (elementModal && window.bootstrap) ? new bootstrap.Modal(elementModal) : null;
  var texteModal = document.getElementById("modalConfirmationTexte");
  var boutonOk = document.getElementById("modalConfirmationOk");
  var actionEnAttente = null;


  document.addEventListener("click", function (evenement) {
    var declencheur = evenement.target.closest("[data-confirmer]");
    if (!declencheur) { return; }
    evenement.preventDefault();

    var message = declencheur.getAttribute("data-confirmer");
    var action = function () {
      var formulaire = declencheur.closest("form");
      if (formulaire && (declencheur.type === "submit")) {
        if (formulaire.requestSubmit) { formulaire.requestSubmit(declencheur); }
        else { formulaire.submit(); }
      } else if (declencheur.href) {
        window.location.href = declencheur.href;
      }
    };

    if (modal) {
      texteModal.textContent = message;
      actionEnAttente = action;
      modal.show();
    } else if (window.confirm(message)) {
      action();
    }
  });

  if (boutonOk) {
    boutonOk.addEventListener("click", function () {
      modal.hide();
      if (actionEnAttente) {
        var action = actionEnAttente;
        actionEnAttente = null;
        action();
      }
    });
  }



  document.addEventListener("submit", function (evenement) {
    var formulaire = evenement.target;
    if (!formulaire.method || formulaire.method.toLowerCase() !== "post") { return; }
    if (formulaire.dataset.envoiEnCours === "1") {
      evenement.preventDefault();
      return;
    }
    formulaire.dataset.envoiEnCours = "1";
    setTimeout(function () {
      if (evenement.defaultPrevented) {
        formulaire.dataset.envoiEnCours = "0";
        return;
      }
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = true;
      });
    }, 0);
  });


  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-envoi-en-cours]").forEach(function (formulaire) {
      formulaire.dataset.envoiEnCours = "0";
      formulaire.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (bouton) {
        bouton.disabled = false;
      });
    });
  });


  document.addEventListener("click", function (evenement) {
    if (evenement.target.closest("[data-imprimer]")) { window.print(); }
  });


  document.querySelectorAll(".alert-success").forEach(function (alerte) {
    setTimeout(function () {
      if (window.bootstrap) { bootstrap.Alert.getOrCreateInstance(alerte).close(); }
    }, 6000);
  });
});