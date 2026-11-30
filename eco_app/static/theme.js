(() => {
  "use strict";
  const root = document.documentElement;
  const button = document.getElementById("theme-toggle");
  if (!button) return;
  let theme = "dark";
  try { if (localStorage.getItem("activity-theme") === "light") theme = "light"; } catch (_) {}
  function render() {
    root.dataset.theme = theme;
    button.textContent = theme === "dark" ? "Modo claro" : "Modo oscuro";
    button.setAttribute("aria-pressed", String(theme === "light"));
  }
  render();
  button.hidden = false;
  button.addEventListener("click", () => {
    theme = theme === "dark" ? "light" : "dark";
    render();
    try { localStorage.setItem("activity-theme", theme); } catch (_) {}
  });
})();
