/* Görev 262: Sosyal Medya — platform filtresi (?platform=). JavaScript yoksa bütün kartlar görünür. */
(function () {
    "use strict";

    var grid = document.getElementById("social-grid");
    var toolbar = document.getElementById("social-toolbar");
    var filter = document.getElementById("series-filter");
    var chips = Array.prototype.slice.call(filter.querySelectorAll(".chip"));

    // Geçersiz ya da boş anahtar "Tümü" sayılır. Seçim adrese ve dil bağlantılarına yansır.
    function show(key) {
        var chosen = chips.filter(function (chip) { return chip.getAttribute("data-platform") === key; })[0];
        if (!chosen) { key = ""; chosen = chips[0]; }
        Array.prototype.forEach.call(grid.children, function (item) {
            item.hidden = Boolean(key) && item.getAttribute("data-platform") !== key;
        });
        chips.forEach(function (chip) { chip.setAttribute("aria-pressed", String(chip === chosen)); });

        var params = new URLSearchParams(window.location.search);
        if (key) params.set("platform", key);
        else params.delete("platform");
        var query = params.toString();
        window.history.replaceState(null, "", window.location.pathname + (query ? "?" + query : "") + window.location.hash);
        if (window.UNAL_UI) {
            document.querySelectorAll(".language-switcher a[data-locale]").forEach(function (link) {
                link.href = window.UNAL_UI.destination(link.getAttribute("data-locale"));
            });
        }
        return chosen;
    }

    // Mobil şerit: sağdaki solma listenin sonunda kalkar.
    function markEnd() {
        filter.classList.toggle("is-end", filter.scrollLeft + filter.clientWidth >= filter.scrollWidth - 1);
    }

    // Yalnız scrollLeft değişir; scrollIntoView sayfayı dikeyde de kaydırır.
    function center(chip) {
        var box = filter.getBoundingClientRect();
        var rect = chip.getBoundingClientRect();
        filter.scrollLeft += rect.left - box.left - (box.width - rect.width) / 2;
        markEnd();
    }

    toolbar.hidden = false;
    filter.addEventListener("scroll", markEnd, { passive: true });
    window.addEventListener("resize", markEnd);
    filter.addEventListener("focusin", function (event) {
        if (event.target.matches(":focus-visible")) center(event.target);
    });
    filter.addEventListener("click", function (event) {
        var chip = event.target.closest(".chip");
        if (chip) show(chip.getAttribute("data-platform"));
    });
    center(show(new URLSearchParams(window.location.search).get("platform") || ""));
})();
