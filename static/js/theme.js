// Runs in <head> before the page paints, so there is no flash of the wrong theme.
(function () {
  var t = null;
  try { t = localStorage.getItem("hf-theme"); } catch (e) { /* storage blocked */ }
  if (t !== "dark" && t !== "light") {
    t = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.setAttribute("data-bs-theme", t);
})();
