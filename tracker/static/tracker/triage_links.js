// Triage card: the cross of a linked vendor ticket removes its hidden input, so saving unlinks it.
document.addEventListener("click", function (event) {
  var button = event.target.closest("[data-unlink]");
  if (!button) return;
  var badge = button.closest("[data-linked-ticket]");
  if (badge) badge.remove();
});
