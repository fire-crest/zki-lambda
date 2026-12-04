/*
  Evergreen SMS webinar: email link "try again" page

  When someone clicks a link in an evergreen email, the watch function's GET /go
  asks Kit for their email. If Kit doesn't answer, it sends them to this page
  (go-error-url), with the same ?to=…&indiv_token=…&utm_… in the address. This
  block points the page's button back at the watch function with the same
  query string, so one click tries again.

  Paste this whole file into the page's settings → Custom Code →
  Custom Javascript. It has no script tags, because Kajabi adds them there.

  On the page, add an ordinary button and set its link to #link-again
  (any button or link whose address ends in #link-again is changed).

  Logs nothing. Only edit the SETTINGS section below.
*/
(function () {
  /* ======================= SETTINGS: edit this only ======================= */

  // Your evergreen-sms-webinar-watch Function URL, then "go"
  var GO_URL = "https://YOUR-FUNCTION-URL.lambda-url.REGION.on.aws/go";

  /* ===================== Nothing below needs editing ===================== */

  var MARKER = "#link-again";

  function pointButtons() {
    // No query string: the watch function sends them to the registration page
    var href = GO_URL + window.location.search;
    var links = document.querySelectorAll("a[href]");
    for (var i = 0; i < links.length; i++) {
      var raw = links[i].getAttribute("href") || "";
      if (raw.slice(-MARKER.length) === MARKER) {
        links[i].setAttribute("href", href);
        links[i].removeAttribute("target"); // stay in the same tab
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", pointButtons);
  } else {
    pointButtons();
  }
})();
