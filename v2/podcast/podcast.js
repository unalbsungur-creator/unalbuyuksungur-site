/* Görev 255: Podcast — sıralama (freshness.js) ve tıkla-yükle YouTube paneli. Kartlar build sırasında üretilir;
   panel açılmadan YouTube'a hiçbir istek gitmez. JavaScript yoksa kart bağlantısı YouTube'a gider. */
(function () {
    "use strict";

    var grid = document.getElementById("podcast-grid");
    var toolbar = document.getElementById("podcast-toolbar");
    var panel = document.getElementById("podcast-panel");
    var locale = (window.UNAL_UI && window.UNAL_UI.locale) || "tr";
    var player = panel.querySelector('[data-panel="player"]');
    var opener = null;

    var episodes = Array.prototype.map.call(grid.children, function (item) {
        return { id: item.getAttribute("data-id"), title: item.querySelector(".work-open").textContent,
                 addedAt: item.getAttribute("data-date"), node: item };
    });

    toolbar.hidden = false;
    toolbar.addEventListener("click", function (event) {
        var chip = event.target.closest(".chip");
        if (!chip) return;
        window.UNAL_FRESH.sortWorks(episodes, chip.getAttribute("data-sort"), locale).forEach(function (episode) {
            grid.appendChild(episode.node);
        });
        toolbar.querySelectorAll(".chip").forEach(function (other) {
            other.setAttribute("aria-pressed", String(other === chip));
        });
    });

    grid.addEventListener("click", function (event) {
        var link = event.target.closest(".work-open");
        if (!link || !panel.showModal || event.ctrlKey || event.metaKey || event.shiftKey) return;
        var id = link.getAttribute("data-video-id");
        if (!/^[A-Za-z0-9_-]{11}$/.test(id)) return;
        event.preventDefault();
        opener = link;

        var card = link.closest("li");
        panel.querySelector("h2").textContent = link.textContent;
        panel.querySelector('[data-panel="meta"]').innerHTML = card.querySelector(".work-meta").innerHTML;
        panel.querySelector('[data-panel="summary"]').textContent = card.querySelector(".podcast-summary").textContent;
        panel.querySelector('[data-panel="watch"]').href = link.href;

        var frame = document.createElement("iframe");
        frame.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0&playsinline=1";
        frame.title = link.textContent + " (YouTube)";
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
