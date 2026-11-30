/*
  Evergreen SMS webinar: sales page visit and buy click counter

  Paste this whole file into the sales page's settings → Custom Code →
  Custom Javascript. It has no script tags, because Kajabi adds them there.
  (To use a Custom Code block in the page content instead, add an opening and
  closing script tag around it.)
  It shows nothing on the page, and doesn't affect the Countdown Hero timer.
  Each time the page loads, it logs a sales_page_visit row to the event log:
  under the subscriber if the address carries ?indiv_token=XXXX (the watch page
  buy button adds it; in Kit emails use ?indiv_token={{ subscriber.indiv_token }}),
  and as an anonymous visit if it doesn't, so broken links still get counted.
  When a buy button is clicked, it also reports the click and which offer to
  the function's /sales-click (logged as cta_click, and the clicked tag is added
  in Kit) without holding up the checkout. Buy buttons are recognised by the
  offer code in their link (…/offers/CODE…), set in OFFERS below.

  Only edit the SETTINGS section below.
*/
(function () {
  /* ======================= SETTINGS: edit this only ======================= */

  // Your evergreen-sms-webinar-watch Function URL, then "page-view"
  var PAGE_VIEW_URL = "https://YOUR-FUNCTION-URL.lambda-url.REGION.on.aws/page-view";

  // Each checkout's offer code (the part after /offers/ in the button's link),
  // and which offer it is: "full" or "6pay"
  var OFFERS = {
    "YOUR-FULL-PAY-OFFER-CODE": "full",
    "YOUR-6-PAY-OFFER-CODE": "6pay"
  };

  /* ===================== Nothing below needs editing ===================== */

  var params = new URLSearchParams(window.location.search);
  var body = { page: "sales" };
  var token = params.get("indiv_token");
  if (token) body.token = token;
  ["utm_source", "utm_medium", "utm_campaign", "utm_content"].forEach(function (name) {
    var value = params.get(name);
    if (value) body[name] = value;
  });

  fetch(PAGE_VIEW_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    keepalive: true // finish sending even if the visitor leaves straight away
  }).catch(function () { /* a missed visit isn't worth bothering the visitor about */ });

  // Buy button clicks. The link is left alone and the checkout opens as normal;
  // keepalive lets the report finish even though the page is being left.
  var CLICK_URL = PAGE_VIEW_URL.replace(/page-view\/?$/, "sales-click");
  var reported = {}; // one report per offer per page load, however often it's clicked

  function offerFor(link) {
    var url;
    try { url = new URL(link.getAttribute("href"), window.location.href); } catch (e) { return null; }
    var match = url.pathname.match(/\/offers\/([^\/]+)/);
    return match && OFFERS.hasOwnProperty(match[1]) ? OFFERS[match[1]] : null;
  }

  function reportClick(event) {
    var link = event.target && event.target.closest ? event.target.closest("a[href]") : null;
    var offer = link ? offerFor(link) : null;
    if (!offer || reported[offer]) return;
    reported[offer] = true;
    var click = { offer: offer };
    if (token) click.token = token;
    try {
      fetch(CLICK_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(click),
        keepalive: true
      }).catch(function () { /* never get in the way of the checkout */ });
    } catch (e) { /* never get in the way of the checkout */ }
  }

  document.addEventListener("click", reportClick, true);     // ordinary clicks and taps
  document.addEventListener("auxclick", reportClick, true);  // middle-click to open in a new tab
})();
