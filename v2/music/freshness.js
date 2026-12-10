/* Görev 253: "YENİ" süresi ve eser sıralaması — katalog, eser sayfası ve ana sayfa şeridi ortak kullanır.
   Süre sayfa açıldığında tarayıcının tarihine göre hesaplanır; build'e gömülmez. */
(function (root) {
    "use strict";

    var NEW_DAYS = 30;
    var DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

    function dayNumber(year, month, day) {
        return Date.UTC(year, month, day) / 86400000;
    }

    // addedAt bugünden en fazla 30 gün önceyse true. "now" yalnız testte verilir.
    function isNew(addedAt, now) {
        var match = DATE.exec(addedAt || "");
        if (!match) return false;
        var today = now || new Date();
        var age = dayNumber(today.getFullYear(), today.getMonth(), today.getDate())
            - dayNumber(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
        return age <= NEW_DAYS;
    }

    // mode: "yeni" (addedAt azalan; aynı günde büyük kimlik önce), "az", "za" (sayfa diline göre).
    function sortWorks(works, mode, locale) {
        var sorted = works.slice();
        if (mode === "az" || mode === "za") {
            var collator = new Intl.Collator(locale || "tr", { sensitivity: "base", numeric: true });
            var direction = mode === "az" ? 1 : -1;
            return sorted.sort(function (a, b) { return direction * collator.compare(a.title, b.title); });
        }
        return sorted.sort(function (a, b) {
            var left = a.addedAt || "", right = b.addedAt || "";
            if (left !== right) return left < right ? 1 : -1;
            return a.id < b.id ? 1 : a.id > b.id ? -1 : 0;
        });
    }

    var api = { NEW_DAYS: NEW_DAYS, isNew: isNew, sortWorks: sortWorks };
    if (typeof module === "object" && module.exports) module.exports = api;
    else root.UNAL_FRESH = api;
})(this);
