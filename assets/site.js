(function () {
  // 1. Theme switcher (Auto -> Light -> Dark)
  var wrap = document.querySelector(".theme-switch");
  var btn = document.getElementById("theme-toggle");
  var modes = ["auto", "light", "dark"];
  var labels = { auto: "Auto", light: "Light", dark: "Dark" };

  function currentTheme() {
    var attr = document.documentElement.getAttribute("data-theme");
    return attr === "light" || attr === "dark" ? attr : "auto";
  }

  function applyTheme(mode) {
    if (mode === "light" || mode === "dark") {
      document.documentElement.setAttribute("data-theme", mode);
      try { localStorage.setItem("tauten-theme", mode); } catch (_) {}
    } else {
      document.documentElement.removeAttribute("data-theme");
      try { localStorage.removeItem("tauten-theme"); } catch (_) {}
    }
    if (btn) {
      btn.textContent = "Theme: " + labels[mode];
      btn.setAttribute("aria-label", "Colour theme: " + labels[mode] + ". Click to switch.");
    }
  }

  if (wrap && btn) {
    wrap.hidden = false;
    applyTheme(currentTheme());
    btn.addEventListener("click", function () {
      var next = modes[(modes.indexOf(currentTheme()) + 1) % modes.length];
      applyTheme(next);
    });
  }

  // 2. Interactive lifecycle walkthrough on the home page
  document.querySelectorAll("[data-tour]").forEach(function (root) {
    var tabs = Array.prototype.slice.call(root.querySelectorAll("[data-step-tab]"));
    var panels = Array.prototype.slice.call(root.querySelectorAll("[data-step-panel]"));
    var prevBtn = root.querySelector("[data-tour-prev]");
    var nextBtn = root.querySelector("[data-tour-next]");
    var counter = root.querySelector("[data-tour-counter]");
    var controls = root.querySelector(".story-controls");
    if (!tabs.length || tabs.length !== panels.length) return;

    var active = 0;

    function show(idx, focusTab) {
      active = Math.max(0, Math.min(panels.length - 1, idx));
      tabs.forEach(function (tab, i) {
        var on = i === active;
        tab.setAttribute("aria-selected", on ? "true" : "false");
        tab.setAttribute("tabindex", on ? "0" : "-1");
        tab.classList.toggle("is-active", on);
      });
      panels.forEach(function (panel, i) {
        var on = i === active;
        panel.hidden = !on;
        panel.classList.toggle("is-active", on);
      });
      if (prevBtn) prevBtn.disabled = active === 0;
      if (nextBtn) nextBtn.disabled = active === panels.length - 1;
      if (counter) counter.textContent = "Step " + (active + 1) + " of " + panels.length;
      if (focusTab && tabs[active]) tabs[active].focus();
    }

    root.setAttribute("data-tour-ready", "true");
    if (controls) controls.hidden = false;

    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { show(i, false); });
      tab.addEventListener("keydown", function (e) {
        if (e.key === "ArrowRight") { e.preventDefault(); show((i + 1) % tabs.length, true); }
        else if (e.key === "ArrowLeft") { e.preventDefault(); show((i - 1 + tabs.length) % tabs.length, true); }
        else if (e.key === "Home") { e.preventDefault(); show(0, true); }
        else if (e.key === "End") { e.preventDefault(); show(tabs.length - 1, true); }
      });
    });

    if (prevBtn) prevBtn.addEventListener("click", function () { show(active - 1, false); });
    if (nextBtn) nextBtn.addEventListener("click", function () { show(active + 1, false); });
    show(0, false);
  });

  // 3. Copy buttons on code quotations (copies clean source lines without line numbers)
  document.querySelectorAll(".quote").forEach(function (fig) {
    var copyBtn = fig.querySelector(".quote-copy");
    if (!copyBtn || !navigator.clipboard) return;
    copyBtn.hidden = false;
    copyBtn.addEventListener("click", function () {
      var lines = Array.prototype.slice.call(fig.querySelectorAll("pre .lc"));
      var text = lines.length
        ? lines.map(function (el) { return el.textContent; }).join("\n")
        : (fig.querySelector("pre code") ? fig.querySelector("pre code").textContent : "");
      navigator.clipboard.writeText(text).then(function () {
        var old = copyBtn.textContent;
        copyBtn.textContent = "Copied";
        copyBtn.classList.add("copied");
        setTimeout(function () {
          copyBtn.textContent = old;
          copyBtn.classList.remove("copied");
        }, 1400);
      }).catch(function () {});
    });
  });
})();
