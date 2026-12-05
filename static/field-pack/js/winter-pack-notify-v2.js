/**
 * Winter Break Hunt Pack demand signal (2026-12-04, honesty follow-up).
 * After a hunt is printed or a printable PDF is downloaded, show a small
 * dismissible card. A "Yes, I'd use this" tap fires GA4 winter_pack_notify,
 * then a short thanks line (no email, no purchase flow). Hidden in print.
 * Never runs on the Nov 23 batch place pages.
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
  var THANKS_MS = 6000;
  var PRINT_EVENTS = {
    mission_printed: 1,
    printable_download: 1,
    home_mission_printed: 1
  };
  var pendingPrint = false;
  var shown = false;
  var hideTimer = 0;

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
      "#kz-winter-pack p{margin:0 0 8px;font-size:1rem;line-height:1.35;color:#152238}" +
      "#kz-winter-pack p:last-of-type{margin-bottom:0}" +
      "#kz-winter-pack .kz-wp-yes{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;padding:8px 16px;border:2px solid #0a4545;border-radius:10px;background:#0f5c5c;color:#fff;font-size:16px;font-weight:700;line-height:1.2;cursor:pointer}" +
      "#kz-winter-pack .kz-wp-yes:hover{background:#0a4545}" +
      "#kz-winter-pack .kz-wp-yes:focus-visible,#kz-winter-pack .kz-wp-x:focus-visible{outline:3px solid #ffcf5a;outline-offset:2px}" +
      "#kz-winter-pack .kz-wp-x{position:absolute;top:2px;right:2px;min-width:44px;min-height:44px;border:0;background:transparent;color:#3d4f6f;font-size:1.4rem;line-height:1;cursor:pointer;border-radius:10px}" +
      "#kz-winter-pack .kz-wp-x:hover{background:rgba(15,92,92,.08)}" +
      "@media print{#kz-winter-pack,#kz-winter-pack-css{display:none !important}}";
    document.head.appendChild(css);
  }

  function visibleBox(el) {
    if (!el || el.hidden || el.getAttribute("hidden") !== null) return null;
    if (el.offsetParent === null && el !== document.body) {
      var cs = window.getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") return null;
    }
    if (!el.offsetHeight) return null;
    return el;
  }

  /* Sit above whatever is already docked at the bottom (newsletter and/or sticky print bar).
     Measure on-screen tops so a CSS offset like the newsletter's 84px sticky gap is not double-counted. */
  function placeCard() {
    var card = document.getElementById("kz-winter-pack");
    if (!card) return;
    var gap = 8;
    var needed = 10;
    var sticky = visibleBox(document.getElementById("seo-hunt-sticky")) ||
      visibleBox(document.querySelector(".seo-hunt-sticky"));
    var nl = visibleBox(document.querySelector("form.kz-nl--print"));
    var vh = window.innerHeight;
    [sticky, nl].forEach(function (el) {
      if (!el) return;
      var fromBottom = vh - el.getBoundingClientRect().top;
      if (fromBottom + gap > needed) needed = fromBottom + gap;
    });
    card.style.bottom = needed + "px";
  }

  function watchStack() {
    placeCard();
    if (watchStack.mo) return;
    var mo = new MutationObserver(placeCard);
    mo.observe(document.body, {
      attributes: true,
      childList: true,
      subtree: true,
      attributeFilter: ["hidden", "class", "style"]
    });
    window.addEventListener("resize", placeCard);
    watchStack.mo = mo;
  }

  function removeCard() {
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = 0;
    }
    var el = document.getElementById("kz-winter-pack");
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }

  function bindDismiss(x) {
    x.addEventListener("click", function () {
      markDone();
      removeCard();
    });
  }

  function makeDismiss() {
    var x = document.createElement("button");
    x.type = "button";
    x.className = "kz-wp-x";
    x.setAttribute("aria-label", "Dismiss");
    x.textContent = "\u00d7";
    bindDismiss(x);
    return x;
  }

  function showThanks(card) {
    while (card.firstChild) card.removeChild(card.firstChild);
    var p = document.createElement("p");
    p.textContent = "Thanks! Look for it here on KidZooKit by Dec 15. No payment now.";
    card.appendChild(p);
    card.appendChild(makeDismiss());
    placeCard();
    if (hideTimer) clearTimeout(hideTimer);
    hideTimer = setTimeout(removeCard, THANKS_MS);
  }

  function showCard() {
    if (shown || blocked() || alreadyDone() || alreadySeenSession()) return;
    if (window.matchMedia && window.matchMedia("print").matches) return;
    shown = true;
    markSeen();
    injectStyle();
    var card = document.createElement("aside");
    card.id = "kz-winter-pack";
    card.className = "no-print";
    card.setAttribute("role", "region");
    card.setAttribute("aria-label", "Winter Break Pack");
    var p = document.createElement("p");
    p.textContent = "Winter Break Pack, $5, coming Dec 15. Want it?";
    var go = document.createElement("button");
    go.type = "button";
    go.className = "kz-wp-yes";
    go.textContent = "Yes, I'd use this";
    go.addEventListener("click", function () {
      var params = { source_page: pathOnly() };
      var venue = venueSlug();
      if (venue) params.venue = venue;
      track("winter_pack_notify", params);
      markDone();
      showThanks(card);
    });
    card.appendChild(p);
    card.appendChild(go);
    card.appendChild(makeDismiss());
    document.body.appendChild(card);
    watchStack();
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
