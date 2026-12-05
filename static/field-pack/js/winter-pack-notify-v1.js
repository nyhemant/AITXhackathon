/**
 * Winter Break Hunt Pack demand signal (2026-12-04).
 * After a hunt is printed or a printable PDF is downloaded, show a small
 * dismissible "notify me" card. GA4 event: winter_pack_notify.
 * No purchase flow or email capture (the weekly list would not be a
 * one-shot pack notice, and Kit has no pack tag in the existing config).
 * Hidden in print. Never runs on the Nov 23 batch place pages.
 */
(function () {
  "use strict";

  var BLOCK = {
    "amnh": 1,
    "national-aquarium-baltimore": 1,
    "st-louis-zoo": 1,
    "lincoln-park-zoo": 1
  };
  var SS_SEEN = "kz_wp_seen";
  var LS_DONE = "kz_wp_done";
  var PRINT_EVENTS = {
    mission_printed: 1,
    printable_download: 1,
    home_mission_printed: 1
  };
  var pendingPrint = false;
  var shown = false;

  function pathOnly() {
    try {
      return location.pathname || "/";
    } catch (_) {
      return "/";
    }
  }

  function venueSlug() {
    try {
      var v = window.__FP_MISSION_VENUE;
      if (v && (v.slug || v.id)) return String(v.slug || v.id);
      var m = pathOnly().match(/^\/field-pack\/([a-z0-9-]+)\/?$/);
      if (m && m[1] && m[1] !== "cards" && m[1] !== "zoos" && m[1] !== "museums" && m[1] !== "aquariums" && m[1] !== "parks") {
        return m[1];
      }
    } catch (_) {}
    return "";
  }

  function blocked() {
    return !!BLOCK[venueSlug()];
  }

  function storeGet(which, key) {
    try {
      return which.getItem(key);
    } catch (_) {
      return null;
    }
  }

  function storeSet(which, key, value) {
    try {
      which.setItem(key, value);
    } catch (_) {}
  }

  function alreadyDone() {
    return storeGet(window.localStorage, LS_DONE) === "1";
  }

  function alreadySeenSession() {
    return storeGet(window.sessionStorage, SS_SEEN) === "1";
  }

  function markSeen() {
    storeSet(window.sessionStorage, SS_SEEN, "1");
  }

  function markDone() {
    storeSet(window.localStorage, LS_DONE, "1");
    markSeen();
  }

  function track(name, params) {
    params = params || {};
    try {
      if (typeof window.FPTrack === "function") {
        window.FPTrack(name, params);
        return;
      }
      var helper = window.OneLessAnalytics;
      if (helper && typeof helper.track === "function") {
        helper.track(name, params);
        return;
      }
      if (typeof window.trackEvent === "function") {
        window.trackEvent(name, params);
        return;
      }
      if (window.__1LESS_ANALYTICS_OFF__ === true) return;
      if (typeof window.gtag === "function") window.gtag("event", name, params);
    } catch (_) {}
  }

  function injectStyle() {
    if (document.getElementById("kz-winter-pack-css")) return;
    var css = document.createElement("style");
    css.id = "kz-winter-pack-css";
    css.textContent =
      "#kz-winter-pack{position:fixed;left:10px;right:10px;bottom:calc(10px + env(safe-area-inset-bottom, 0px));z-index:91;width:auto;max-width:420px;margin:0 auto;padding:12px 44px 12px 14px;box-sizing:border-box;border:2px solid #0f5c5c;border-radius:14px;background:#fffdf7;box-shadow:0 6px 20px rgba(21,34,56,.2);color:#152238;font-family:-apple-system,BlinkMacSystemFont,\"Segoe UI\",system-ui,sans-serif}" +
      "body.has-hunt-sticky #kz-winter-pack{bottom:calc(84px + env(safe-area-inset-bottom, 0px))}" +
      "body.has-kz-nl-print #kz-winter-pack{bottom:calc(120px + env(safe-area-inset-bottom, 0px))}" +
      "#kz-winter-pack p{margin:0 0 8px;font-size:1rem;line-height:1.35;color:#152238}" +
      "#kz-winter-pack .kz-wp-notify{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;padding:8px 16px;border:2px solid #0a4545;border-radius:10px;background:#0f5c5c;color:#fff;font-size:16px;font-weight:700;line-height:1.2;cursor:pointer}" +
      "#kz-winter-pack .kz-wp-notify:hover{background:#0a4545}" +
      "#kz-winter-pack .kz-wp-notify:focus-visible,#kz-winter-pack .kz-wp-x:focus-visible{outline:3px solid #ffcf5a;outline-offset:2px}" +
      "#kz-winter-pack .kz-wp-x{position:absolute;top:2px;right:2px;min-width:44px;min-height:44px;border:0;background:transparent;color:#3d4f6f;font-size:1.4rem;line-height:1;cursor:pointer;border-radius:10px}" +
      "#kz-winter-pack .kz-wp-x:hover{background:rgba(15,92,92,.08)}" +
      "@media print{#kz-winter-pack,#kz-winter-pack-css{display:none !important}}";
    document.head.appendChild(css);
  }

  function liftForNewsletter() {
    var box = document.querySelector("form.kz-nl--print:not([hidden])");
    if (box) document.body.classList.add("has-kz-nl-print");
    else document.body.classList.remove("has-kz-nl-print");
  }

  function removeCard() {
    var el = document.getElementById("kz-winter-pack");
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }

  function showCard() {
    if (shown || blocked() || alreadyDone() || alreadySeenSession()) return;
    if (window.matchMedia && window.matchMedia("print").matches) return;
    shown = true;
    markSeen();
    injectStyle();
    liftForNewsletter();
    var card = document.createElement("aside");
    card.id = "kz-winter-pack";
    card.className = "no-print";
    card.setAttribute("role", "region");
    card.setAttribute("aria-label", "Winter Break Pack");
    var p = document.createElement("p");
    p.textContent = "Winter Break Pack, $5, coming Dec 15: notify me.";
    var go = document.createElement("button");
    go.type = "button";
    go.className = "kz-wp-notify";
    go.textContent = "Notify me";
    go.addEventListener("click", function () {
      var params = { source_page: pathOnly() };
      var venue = venueSlug();
      if (venue) params.venue = venue;
      track("winter_pack_notify", params);
      markDone();
      removeCard();
    });
    var x = document.createElement("button");
    x.type = "button";
    x.className = "kz-wp-x";
    x.setAttribute("aria-label", "Dismiss");
    x.textContent = "\u00d7";
    x.addEventListener("click", function () {
      markDone();
      removeCard();
    });
    card.appendChild(p);
    card.appendChild(go);
    card.appendChild(x);
    document.body.appendChild(card);
  }

  function requestShowAfterPrint() {
    pendingPrint = true;
  }

  function maybeShowAfterPrint() {
    if (!pendingPrint) return;
    pendingPrint = false;
    showCard();
  }

  function onProductEvent(name) {
    if (!PRINT_EVENTS[name]) return;
    if (name === "printable_download") {
      showCard();
      return;
    }
    requestShowAfterPrint();
  }

  function wrapFn(owner, key) {
    if (!owner) return;
    var orig = owner[key];
    if (typeof orig !== "function" || orig._kzWp) return;
    function wrapped(name, params) {
      try {
        onProductEvent(String(name || ""));
      } catch (_) {}
      return orig.apply(this, arguments);
    }
    wrapped._kzWp = true;
    owner[key] = wrapped;
  }

  function wrapGtag() {
    var orig = window.gtag;
    if (typeof orig !== "function" || orig._kzWp) return;
    function wrapped() {
      try {
        if (arguments[0] === "event") onProductEvent(String(arguments[1] || ""));
      } catch (_) {}
      return orig.apply(this, arguments);
    }
    wrapped._kzWp = true;
    window.gtag = wrapped;
  }

  function hookTrackers() {
    wrapFn(window, "FPTrack");
    wrapFn(window, "trackEvent");
    if (window.OneLessAnalytics) wrapFn(window.OneLessAnalytics, "track");
    wrapGtag();
  }

  function onPrintableLink(ev) {
    if (ev.type === "auxclick" && ev.button !== 1) return;
    var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!a) return;
    var path;
    try {
      path = new URL(a.getAttribute("href"), location.href).pathname;
    } catch (_) {
      return;
    }
    if (!/^\/printables\/pdf\/(?:(letter|a4)\/)?([a-z0-9-]+)\.pdf$/.test(path)) return;
    showCard();
  }

  if (blocked()) return;

  hookTrackers();
  setTimeout(hookTrackers, 0);
  window.addEventListener("afterprint", maybeShowAfterPrint);
  if (window.matchMedia) {
    var mq = window.matchMedia("print");
    var onMq = function (e) {
      if (e && e.matches === false) maybeShowAfterPrint();
    };
    if (mq.addEventListener) mq.addEventListener("change", onMq);
    else if (mq.addListener) mq.addListener(onMq);
  }
  document.addEventListener("click", onPrintableLink, true);
  document.addEventListener("auxclick", onPrintableLink, true);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", hookTrackers);
  }
})();
