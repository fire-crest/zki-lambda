/*
  Evergreen SMS webinar: thank-you page block ("Start watching now")

  Paste this whole file into the thank-you page's settings → Custom Code →
  Custom Javascript. It has no script tags, because Kajabi adds them there.
  (To use a Custom Code block in the page content instead, add an opening and
  closing script tag around it.)

  On the page, add an ordinary button and set its link to #start-watching
  (any button or link whose address ends in #start-watching is changed).

  What it does:
    1. Greys the button out and shows WAITING_TEXT on it.
    2. Reads the email the registration page kept in this browser tab, and
       asks the watch function's /watch-link every few seconds whether this
       person's watch timer has started (usually a minute or two after
       registering).
    3. When it has: puts their personal watch link on the button, puts the
       button's own words back and makes it clickable.
    4. If that hasn't happened after GIVE_UP_AFTER_SECONDS, or the email
       wasn't kept (e.g. the page was opened in a new tab), or the function
       says its settings are broken, shows GAVE_UP_TEXT
       on the button instead and leaves it greyed out. Their link is in the
       confirmation email either way.

  In Kajabi's page editor the button is left alone, so it can be edited.

  Only edit the SETTINGS section below.
*/
(function () {
  /* ======================= SETTINGS: edit this only ======================= */

  // Your evergreen-sms-webinar-watch Function URL, then "watch-link"
  var WATCH_LINK_URL = "https://YOUR-FUNCTION-URL.lambda-url.REGION.on.aws/watch-link";

  // What the button says while the link is being got ready
  var WAITING_TEXT = "Getting your viewing link ready…";

  // What the button says if the link can't be got here (it's in their email)
  var GAVE_UP_TEXT = "Your viewing link is on its way to your inbox";

  // How often to ask, and when to stop asking (seconds)
  var ASK_EVERY_SECONDS = 4;
  var GIVE_UP_AFTER_SECONDS = 180;

  /* ===================== Nothing below needs editing ===================== */

  var MARKER = "#start-watching";
  var EMAIL_KEY = "registration_email"; // written by the registration page block
  var REQUEST_TIMEOUT_MS = 8000;

  if (window.self !== window.top) return; // Kajabi's page editor

  var buttons = [];
  var ready = false;

  function findButtons() {
    var links = document.querySelectorAll("a[href]");
    for (var i = 0; i < links.length; i++) {
      var raw = links[i].getAttribute("href") || "";
      if (raw.slice(-MARKER.length) === MARKER) {
        buttons.push({ el: links[i], html: links[i].innerHTML });
      }
    }
  }

  function blockClick(event) {
    if (!ready) event.preventDefault();
  }

  function setWaiting(text) {
    buttons.forEach(function (b) {
      b.el.textContent = text;
      b.el.setAttribute("aria-disabled", "true");
      b.el.style.opacity = "0.6";
      b.el.style.cursor = "default";
    });
  }

  function setReady(link) {
    ready = true;
    buttons.forEach(function (b) {
      // Swap in a fresh copy of the button: Kajabi attaches its own click handler
      // to "#" links when the page loads, and it would go on cancelling the click
      // after the link changes. A copy looks the same but has no handlers.
      var fresh = b.el.cloneNode(false);
      fresh.innerHTML = b.html;
      fresh.setAttribute("href", link);
      fresh.removeAttribute("target"); // same tab
      fresh.removeAttribute("aria-disabled");
      fresh.style.opacity = "";
      fresh.style.cursor = "";
      b.el.parentNode.replaceChild(fresh, b.el);
      b.el = fresh;
    });
  }

  function giveUp() {
    setWaiting(GAVE_UP_TEXT);
  }

  function readEmail() {
    try { return (sessionStorage.getItem(EMAIL_KEY) || "").trim(); } catch (e) { return ""; }
  }

  function start() {
    findButtons();
    if (!buttons.length) return;
    buttons.forEach(function (b) { b.el.addEventListener("click", blockClick); });
    setWaiting(WAITING_TEXT);

    var email = readEmail();
    if (!email) { giveUp(); return; }

    var stopAt = Date.now() + GIVE_UP_AFTER_SECONDS * 1000;

    function askAgain() {
      if (Date.now() >= stopAt) { giveUp(); return; }
      setTimeout(ask, ASK_EVERY_SECONDS * 1000);
    }

    function ask() {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = controller ? setTimeout(function () { controller.abort(); }, REQUEST_TIMEOUT_MS) : null;
      fetch(WATCH_LINK_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email }),
        signal: controller ? controller.signal : undefined
      }).then(function (response) {
        if (timer) clearTimeout(timer);
        // 400: the email kept isn't usable. 503: the function's settings are broken.
        // Asking again won't help either (and each 503 emails admin)
        if (response.status === 400 || response.status === 503) return { stop: true };
        return response.json().catch(function () { return {}; });
      }).then(function (reply) {
        if (reply.stop) { giveUp(); return; }
        if (reply.ready === true && typeof reply.link === "string" && reply.link.indexOf("https://") === 0) {
          setReady(reply.link);
        } else {
          askAgain();
        }
      }).catch(function () {
        if (timer) clearTimeout(timer);
        askAgain(); // network trouble: keep trying until GIVE_UP_AFTER_SECONDS
      });
    }

    ask();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
