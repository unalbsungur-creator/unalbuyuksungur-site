/* Görev 255–256: Podcast — seri filtresi, sıralama (freshness.js) ve tıkla-yükle YouTube paneli. Kartlar build sırasında üretilir;
   panel açılmadan YouTube'a hiçbir istek gitmez. JavaScript yoksa kart bağlantısı YouTube'a gider. */
(function () {
    "use strict";

    var grid = document.getElementById("podcast-grid");
    var toolbar = document.getElementById("podcast-toolbar");
    var panel = document.getElementById("podcast-panel");
    var player = panel.querySelector('[data-panel="player"]');
    var seriesFilter = document.getElementById("series-filter");
    var sortFilter = document.getElementById("sort-filter");
    var opener = null;

    // Kartlar sayfada seri sırasıyla gelir; "Seri sırası" bu ilk diziye döner.
    var episodes = Array.prototype.map.call(grid.children, function (item) {
        return { id: item.getAttribute("data-id"), title: item.querySelector(".work-open").textContent,
                 series: item.getAttribute("data-series"), node: item };
    });

    function press(group, chosen) {
        group.querySelectorAll(".chip").forEach(function (chip) {
            chip.setAttribute("aria-pressed", String(chip === chosen));
        });
    }

    // Geçersiz ya da boş anahtar "Tümü" sayılır. Seçim ?seri= olarak adrese ve dil bağlantılarına yansır.
    function showSeries(key) {
        var chips = Array.prototype.slice.call(seriesFilter.querySelectorAll(".chip"));
        var chosen = chips.filter(function (chip) { return chip.getAttribute("data-series") === key; })[0];
        if (!chosen) { key = ""; chosen = chips[0]; }
        episodes.forEach(function (episode) { episode.node.hidden = Boolean(key) && episode.series !== key; });
        press(seriesFilter, chosen);

        var params = new URLSearchParams(window.location.search);
        if (key) params.set("seri", key);
        else params.delete("seri");
        var query = params.toString();
        window.history.replaceState(null, "", window.location.pathname + (query ? "?" + query : "") + window.location.hash);
        if (window.UNAL_UI) {
            document.querySelectorAll(".language-switcher a[data-locale]").forEach(function (link) {
                link.href = window.UNAL_UI.destination(link.getAttribute("data-locale"));
            });
        }
    }

    // Mobil şerit: sağdaki solma listenin sonunda kalkar.
    function markEnd() {
        seriesFilter.classList.toggle("is-end",
            seriesFilter.scrollLeft + seriesFilter.clientWidth >= seriesFilter.scrollWidth - 1);
    }

    // Düğmeyi şeridin ortasına alır. scrollIntoView sayfayı dikeyde de kaydırdığı için yalnız scrollLeft değişir.
    function center(chip) {
        var box = seriesFilter.getBoundingClientRect();
        var rect = chip.getBoundingClientRect();
        seriesFilter.scrollLeft += rect.left - box.left - (box.width - rect.width) / 2;
        markEnd();
    }

    toolbar.hidden = false;
    seriesFilter.addEventListener("scroll", markEnd, { passive: true });
    window.addEventListener("resize", markEnd);
    // Tab ile gelinen düğme yarım kalmasın. Fare/dokunma odağında şerit oynamaz (tıklama kaçmasın).
    seriesFilter.addEventListener("focusin", function (event) {
        if (event.target.matches(":focus-visible")) center(event.target);
    });
    seriesFilter.addEventListener("click", function (event) {
        var chip = event.target.closest(".chip");
        if (chip) showSeries(chip.getAttribute("data-series"));
    });
    sortFilter.addEventListener("click", function (event) {
        var chip = event.target.closest(".chip");
        if (!chip) return;
        // A–Z her dilde Türkçe harf sırasıyla, bölüm adına göre.
        var ordered = chip.getAttribute("data-sort") === "az" ? window.UNAL_FRESH.sortWorks(episodes, "az", "tr") : episodes;
        ordered.forEach(function (episode) { grid.appendChild(episode.node); });
        press(sortFilter, chip);
    });
    showSeries(new URLSearchParams(window.location.search).get("seri") || "");
    center(seriesFilter.querySelector('[aria-pressed="true"]'));

    grid.addEventListener("click", function (event) {
        var link = event.target.closest(".work-open");
        if (!link || !panel.showModal || event.ctrlKey || event.metaKey || event.shiftKey) return;
        var id = link.getAttribute("data-video-id");
        if (!/^[A-Za-z0-9_-]{11}$/.test(id)) return;
        event.preventDefault();
        opener = link;

        var card = link.closest("li");
        var heading = panel.querySelector("h2");
        var name = card.querySelector(".podcast-series").textContent + " — " + link.textContent;
        heading.textContent = name;
        heading.lang = card.querySelector(".podcast-series").lang;
        panel.querySelector('[data-panel="meta"]').innerHTML = card.querySelector(".work-meta").innerHTML;
        panel.querySelector('[data-panel="summary"]').textContent = card.querySelector(".podcast-summary").textContent;
        panel.querySelector('[data-panel="watch"]').href = link.href;

        var frame = document.createElement("iframe");
        frame.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0&playsinline=1";
        frame.title = name + " (YouTube)";
        frame.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
        frame.referrerPolicy = "strict-origin-when-cross-origin";
        frame.allowFullscreen = true;
        player.replaceChildren(frame);
        document.documentElement.classList.add("panel-open");
        panel.showModal();
    });

    panel.querySelector(".panel-close").addEventListener("click", function () { panel.close(); });
    // Arka plana (backdrop) tıklama paneli kapatır; Esc tarayıcının dialog davranışıdır.
    panel.addEventListener("click", function (event) { if (event.target === panel) panel.close(); });
    panel.addEventListener("close", function () {
        player.replaceChildren();
        document.documentElement.classList.remove("panel-open");
        if (opener) opener.focus();
    });
})();
