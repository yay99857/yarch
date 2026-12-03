/* Yarch website: copy buttons and the theme filter. No dependencies. */
(function () {
  "use strict";

  // Copy a command from the nearest .cmd box.
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var box = btn.closest(".cmd");
      var code = box && box.querySelector("code");
      if (!code) return;
      var text = code.textContent.trim();

      var done = function (label) {
        var old = btn.textContent;
        btn.textContent = label;
        btn.classList.add("ok");
        setTimeout(function () {
          btn.textContent = old;
          btn.classList.remove("ok");
        }, 1500);
      };

      var fallback = function () {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.top = "-1000px";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try {
          document.execCommand("copy");
          done("Copied");
        } catch (e) {
          done("Select");
        } finally {
          ta.remove();
        }
      };

      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function () {
          done("Copied");
        }).catch(fallback);
      } else {
        fallback();
      }
    });
  });

  // Filter the theme grid (themes.html).
  var grid = document.querySelector("[data-theme-grid]");
  if (!grid) return;

  var buttons = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var cards = Array.prototype.slice.call(grid.querySelectorAll(".tcard"));
  var count = document.querySelector("[data-count]");

  function apply(filter) {
    var shown = 0;
    cards.forEach(function (card) {
      var visible = filter === "all" || card.getAttribute("data-scheme") === filter;
      card.hidden = !visible;
      if (visible) shown++;
    });
    buttons.forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-filter") === filter));
    });
    if (count) count.textContent = shown + (shown === 1 ? " theme" : " themes");
  }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      apply(b.getAttribute("data-filter"));
    });
  });
})();
