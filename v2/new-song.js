/* Görev 253: ana sayfa yeni şarkı şeridi. Şerit build'de en son eklenen eser(ler) için gizli üretilir; burada
   30 günlük süre ve ziyaretçinin kapatma tercihi denetlenir. Depolama erişilemezse şerit normal gösterilir. */
(function () {
    "use strict";
    var STORAGE_KEY = "unal-v2-new-song";
    var bar = document.getElementById("new-song");
    if (!bar || !window.UNAL_FRESH || !window.UNAL_FRESH.isNew(bar.getAttribute("data-added"))) return;
    var works = bar.getAttribute("data-works");

    try {
        if (window.localStorage.getItem(STORAGE_KEY) === works) return;
    } catch (_error) { /* Tercih okunamıyorsa şerit gösterilir. */ }

    bar.querySelector(".new-song-close").addEventListener("click", function () {
        bar.hidden = true;
        try { window.localStorage.setItem(STORAGE_KEY, works); } catch (_error) { /* Yalnız bu görünümde kapanır. */ }
    });
    bar.hidden = false;
})();
