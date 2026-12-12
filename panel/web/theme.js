// the saved theme before the first paint (a file, because the page's CSP allows no inline script)
try { const t = localStorage.getItem("panel.theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
