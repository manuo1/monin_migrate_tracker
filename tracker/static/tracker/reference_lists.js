// Page and tab inputs: reference list with search (Tom Select); free entry stays possible.
// Inputs carry list="reference-pages" or list="reference-tabs"; the datalists in #reference-lists give the values:
// value = French name (the stored one), data-label = name in the active language (displayed), data-en = English name.
// French interface: both languages are searched; English interface: the English name only (French if none). For staff (data-staff="true"), a value outside the list is highlighted.
(function () {
  "use strict";
  if (!window.TomSelect) return; // CDN unreachable: the plain input + datalist still work.
  var container = document.getElementById("reference-lists");
  var texts = document.getElementById("js-strings").dataset; // translated by the template
  var staff = container !== null && container.dataset.staff === "true";

  document.querySelectorAll("input[list='reference-pages'], input[list='reference-tabs']").forEach(function (input) {
    var entries = Array.prototype.map.call(
      document.querySelectorAll("#" + input.getAttribute("list") + " option"),
      function (option) {
        return {
          value: option.value,
          text: option.dataset.label || option.value,
          // English interface with an English name: only that name is searched (not the French one).
          search: option.dataset.en && option.dataset.label === option.dataset.en
            ? option.dataset.en
            : option.value + " " + (option.dataset.en || ""),
        };
      }
    );
    var values = entries.map(function (entry) { return entry.value; });
    var current = input.value.trim();
    // The stored value stays displayed even when it is not in the reference list.
    var options = current && values.indexOf(current) === -1 ? [{ value: current, text: current, search: current }].concat(entries) : entries;
    var select = new TomSelect(input, {
      options: options,
      searchField: ["text", "search"],
      items: current ? [current] : [],
      delimiter: "\u001f", // page names may contain commas
      maxItems: 1,
      maxOptions: null,
      create: true,
      createOnBlur: true,
      persist: false,
      selectOnTab: true,
      placeholder: texts.refPlaceholder,
      render: {
        option_create: function (data, escape) {
          var parts = texts.refCreate.split("{value}");
          return '<div class="create">' + escape(parts[0]) + "<strong>" + escape(data.input) + "</strong>" + escape(parts[1] || "") + "</div>";
        },
        no_results: function (data, escape) {
          return '<div class="no-results">' + escape(texts.refNoMatch) + "</div>";
        },
      },
    });

    function mark() {
      if (!staff) return;
      var value = (select.getValue() || "").trim();
      var outside = value !== "" && values.indexOf(value) === -1;
      select.control.classList.toggle("bg-warning-subtle", outside);
      select.control.classList.toggle("border-warning", outside);
      select.control.title = outside ? texts.refOutside : "";
    }
    select.on("change", mark);
    mark();
  });
})();
