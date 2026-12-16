// Loaded before the page is drawn, so that the theme does not flash
(function () {
    const light = matchMedia("(prefers-color-scheme: light)");
    function apply() {
        const choice = localStorage.getItem("theme") || "auto";
        document.documentElement.dataset.theme =
            choice === "auto" ? (light.matches ? "light" : "dark") : choice;
    }
    window.setTheme = (choice) => {
        localStorage.setItem("theme", choice);
        apply();
    };
    light.addEventListener("change", apply);
    apply();
})();
