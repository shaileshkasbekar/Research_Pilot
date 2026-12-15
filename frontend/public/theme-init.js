// Apply the saved theme before the first paint (prevents a flash of the wrong theme).
// Kept in a separate file (not inline) so the Content-Security-Policy can forbid inline scripts.
// ResearchPilot is dark-first: dark unless the user picked light (or "system" on a light OS).
(function () {
  try {
    var t = localStorage.getItem("researchpilot_theme");
    var dark = t === "dark" || !t || (t === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    if (dark) document.documentElement.classList.add("dark");
  } catch (e) {
    document.documentElement.classList.add("dark");
  }
})();
