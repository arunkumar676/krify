// Runs in <head>, before the first paint, so a saved light theme doesn't flash dark first.
// (sidepanel.js reads and writes the same "krify-theme" key when you press the sun / moon button.)
try {
  document.documentElement.dataset.theme = localStorage.getItem("krify-theme") === "light" ? "light" : "dark";
} catch {
  document.documentElement.dataset.theme = "dark";
}
