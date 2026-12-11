<!-- Evergreen buy buttons (11 Dec 2026). For /case-studies and /sms-tour.
     With indiv_token in the address: buy buttons go to /go?to=sales (the subscriber's own cart),
     passing on the email link's four UTMs unchanged.
     Without a token: they go to FALLBACK, never to /go (a missing token sends a failure email).
     In Kajabi, set every buy button's URL to #buy-sms; this script replaces it. -->
<script>
(function () {
  var PLACEHOLDER = '#buy-sms';       // set each buy button's URL to exactly this in Kajabi
  var FALLBACK = 'https://www.derekandjo.com/thrhf-register';

  function run() {
    var here = new URLSearchParams(window.location.search);
    var token = here.get('indiv_token');
    var target;
    if (token) {
      var p = new URLSearchParams();
      p.set('to', 'sales');
      p.set('indiv_token', token);
      ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content'].forEach(function (k) {
        if (here.get(k)) p.set(k, here.get(k));
      });
      target = 'https://www.derekandjo.com/go?' + p.toString();
    } else {
      target = FALLBACK;
    }
    document.querySelectorAll('a[href$="' + PLACEHOLDER + '"]').forEach(function (a) {
      a.setAttribute('href', target);
      a.removeAttribute('target');
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run);
  else run();
})();
</script>
