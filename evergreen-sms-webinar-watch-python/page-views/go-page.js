/*
  Evergreen SMS webinar: email link redirect page ("/go")

  Every Countdown Hero link in the evergreen emails goes through this page, so
  the link in the email is on our own website and carries no email address.
  (Microsoft files an email in Junk when its link points at Countdown Hero with
  the subscriber's email address in it.)

  The email links look like this, all on one line:
    https://YOUR-SITE/go?to=watch&indiv_token={{subscriber.indiv_token}}
      &utm_source=kit&utm_medium=email&utm_campaign=evergreen&utm_content=eg-confirm

  to = watch (the workshop), rewatch (the replay, in the cart) or sales (the
  sales page). This block sends the browser straight on to the watch function's
  GET /go with the same query string. The watch function gets the email from
  Kit and sends the browser on to the right Countdown Hero link.

  Paste this whole file into the page's settings → Custom Code →
  Custom Javascript. It has no script tags, because Kajabi adds them there.
  Leave the page itself empty, apart from one short line such as
  "Taking you there…" in case the redirect takes a moment.

  In Kajabi's page editor nothing happens, so the page can be edited. With no
  "to=" in the address (Kajabi's own previews, search engines, someone typing
  the address), it goes straight to the registration page without calling the
  watch function, so no failure email is sent.

  Logs nothing. Only edit the SETTINGS section below.
*/
(function () {
  /* ======================= SETTINGS: edit this only ======================= */

  // Your evergreen-sms-webinar-watch Function URL, then "go"
  var GO_URL = "https://euj4ofdmezlpahlu3wz45olh5m0ozsod.lambda-url.eu-north-1.on.aws/go";

  // Where to send visits with no "to=" in the address: the registration page
  var NO_LINK_URL = "https://YOUR-SITE/thrhf-register";

  /* ===================== Nothing below needs editing ===================== */

  if (window.self !== window.top) return; // Kajabi's page editor
  if (!new URLSearchParams(window.location.search).get("to")) {
    window.location.replace(NO_LINK_URL); // not an email link
    return;
  }
  window.location.replace(GO_URL + window.location.search);
})();
