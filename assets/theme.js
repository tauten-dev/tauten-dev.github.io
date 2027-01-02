(function () {
  try {
    var saved = localStorage.getItem("tauten-theme");
    if (saved === "light" || saved === "dark") {
      document.documentElement.setAttribute("data-theme", saved);
    }
  } catch (_) {}
})();
