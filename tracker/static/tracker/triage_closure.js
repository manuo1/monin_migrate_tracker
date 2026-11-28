// Triage card, rule T3 (the server enforces it): a closure reason closes the ticket, so picking one selects the
// hidden "closed" status unless the current status is already final; picking a non-final status clears the reason.
(function () {
  var form = document.querySelector("form[data-final-statuses]");
  if (!form) return;
  var finals = form.dataset.finalStatuses.split(" ");

  form.addEventListener("change", function (event) {
    var target = event.target;
    if (target.name === "closure_reason" && target.value) {
      var current = form.querySelector("input[name='status']:checked");
      if (current && finals.indexOf(current.value) !== -1) return;
      var closed = form.querySelector("input[data-closed-status]");
      if (closed) closed.checked = true;
    } else if (target.name === "status" && finals.indexOf(target.value) === -1) {
      var none = form.querySelector("input[name='closure_reason'][value='']");
      if (none) none.checked = true;
    }
  });
})();
