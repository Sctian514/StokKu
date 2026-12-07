function toggleStokkuTheme() {
    const root = document.documentElement;
    const dark = root.dataset.theme
        ? root.dataset.theme === "dark"
        : window.matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("stokku-theme", root.dataset.theme); } catch {}
}
try {
    const saved = localStorage.getItem("stokku-theme");
    if (saved === "dark" || saved === "light") document.documentElement.dataset.theme = saved;
} catch {}
function markCurrentNavigation() {
    const links = [...document.querySelectorAll(".nav-links a")];
    const path = window.location.pathname;
    const current = links.filter(link => path.startsWith(link.pathname))
        .sort((left, right) => right.pathname.length - left.pathname.length)[0];
    for (const link of links) {
        if (link === current) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
    }
}
document.addEventListener("DOMContentLoaded", markCurrentNavigation);
document.addEventListener("htmx:afterSettle", markCurrentNavigation);
if (!document.documentElement.dataset.theme && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    document.documentElement.dataset.theme = "dark";
}
