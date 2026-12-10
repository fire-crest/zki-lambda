/* thank-you-progress-messages.js  (v2, 9 Dec 2026)
   Add-on for the registration thank-you page (/thrhf-ty). Paste BELOW the existing watch-link block.
   1. While the button says "Getting your viewing link ready…", shows a yellow progress bar and
      horsey messages under it. When the button is ready: "All tacked up! Click Watch Now to start watching."
   2. NEW: when the button says "…on its way to your inbox", shows the hidden inbox help panel
      (the Custom Code block with id="zki-inbox-help"). The panel stays hidden in every other case.
   It only watches the button's words. It never changes the button or how it works. */
(function () {
  'use strict';

  /* ---------- Settings you can change ---------- */
  var MESSAGES = [
    'Catching a pony from the field',
    'Filling haynet',
    'Scraping the mud off',
    'Brushing tail',
    'Picking out hooves',
    'Cutting up carrots',
    'Untangling forelock',
    'Finding the other glove',
    'Checking the saddle fits',
    'Saddling up',
    'Doing up the girth, gently, one hole at a time',
    'Buckling up hat',
    'Slipping bridle on',
    'Walking to the arena'
  ];
  var READY_MESSAGE = 'All tacked up! Click Watch Now to start watching.';
  var SECONDS_PER_MESSAGE = 3.5;
  var BAR_COLOUR = '#f2c230';          // yellow, to match the button
  // Words from the button's two "not ready" states (only need to be part of the text):
  var LOADING_WORDS = 'Getting your viewing link ready';
  var INBOX_WORDS = 'on its way to your inbox';
  var BUTTON_HREF = '#start-watching'; // the button's link when the page opens
  var PANEL_ID = 'zki-inbox-help';     // the hidden inbox help panel
  /* --------------------------------------------- */

  var started = false;

  function words(el) { return (el && el.textContent || '').replace(/\s+/g, ' ').trim(); }
  function has(el, w) { return words(el).toLowerCase().indexOf(w.toLowerCase()) !== -1; }

  function addStyles() {
    var css =
      '.zki-prog{max-width:440px;margin:18px auto 0;text-align:center;font-size:18px;line-height:1.4}' +
      '.zki-prog-bar{height:6px;border-radius:3px;background:rgba(127,127,127,.22);overflow:hidden;position:relative}' +
      '.zki-prog-fill{height:100%;width:0;border-radius:3px;background:' + BAR_COLOUR + ';transition:width .6s ease;position:relative;overflow:hidden}' +
      '.zki-prog-fill:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,transparent,rgba(255,255,255,.55),transparent);transform:translateX(-100%);animation:zki-shine 1.6s infinite}' +
      '.zki-prog-msg{margin-top:10px;min-height:1.4em;transition:opacity .35s ease}' +
      '.zki-prog-msg.zki-fade{opacity:0}' +
      '.zki-dots span{display:inline-block;animation:zki-bob 1.2s infinite}' +
      '.zki-dots span:nth-child(2){animation-delay:.15s}.zki-dots span:nth-child(3){animation-delay:.3s}' +
      '.zki-prog.zki-done .zki-prog-fill:after,.zki-prog.zki-done .zki-dots{display:none}' +
      '.zki-prog.zki-done .zki-prog-msg{font-weight:600}' +
      '@keyframes zki-shine{to{transform:translateX(100%)}}' +
      '@keyframes zki-bob{0%,60%,100%{transform:translateY(0)}30%{transform:translateY(-4px)}}' +
      '@media (prefers-reduced-motion:reduce){.zki-prog-fill,.zki-prog-msg{transition:none}.zki-prog-fill:after,.zki-dots span{animation:none}}';
    var s = document.createElement('style');
    s.appendChild(document.createTextNode(css));
    document.head.appendChild(s);
  }

  /* ---------- Footer at the bottom of the screen ----------
     The page is short, so on a laptop the footer sat halfway up. This stretches the
     button's section (just enough) so the footer sits at the bottom of the window. */
  var buttonSection = null, panelSection = null;
  function sectionOf(el) {
    return el && el.closest ? el.closest('section, .section') : null;
  }
  function fitFooter() {
    if (buttonSection) buttonSection.style.minHeight = '';
    if (panelSection) panelSection.style.minHeight = '';
    // Stretch the panel's section when the panel shows, so the space goes below it; otherwise the button's.
    var panel = document.getElementById(PANEL_ID);
    var s = (panel && panel.style.display === 'block' && panelSection) ? panelSection : (buttonSection || panelSection);
    if (!s) return;
    // Bottom of the page's content (the footer), measured from the top of the page.
    // Skips layers that float over the page (e.g. the cookie banner's full-screen wrapper).
    var bottom = 0, kids = document.body.children;
    for (var k = 0; k < kids.length; k++) {
      var pos = getComputedStyle(kids[k]).position;
      if (pos === 'fixed' || pos === 'absolute') continue;
      var r = kids[k].getBoundingClientRect();
      if (r.height > 0 && r.bottom + window.scrollY > bottom) bottom = r.bottom + window.scrollY;
    }
    var gap = window.innerHeight - bottom;
    if (gap > 0) {
      s.style.boxSizing = 'border-box';    // so min-height includes the section's padding
      s.style.minHeight = (s.offsetHeight + gap) + 'px';
    }
  }
  function setupFooter() {
    buttonSection = sectionOf(document.querySelector('a[href="' + BUTTON_HREF + '"]'));
    panelSection = sectionOf(document.getElementById(PANEL_ID));
    fitFooter();
    window.addEventListener('resize', fitFooter);
    window.addEventListener('load', fitFooter);
  }

  /* ---------- Inbox help panel ---------- */
  function showPanel() {
    var p = document.getElementById(PANEL_ID);
    if (!p) return false;
    p.style.display = 'block';
    fitFooter();
    return true;
  }

  // Watch for the button reaching the inbox words (straight away, or after the bar), for up to 10 minutes.
  function watchForInbox() {
    var tries = 0;
    var look = setInterval(function () {
      tries++;
      var links = document.querySelectorAll('a');
      for (var k = 0; k < links.length; k++) {
        if (has(links[k], INBOX_WORDS)) {
          if (showPanel()) clearInterval(look);
          return;
        }
      }
      if (tries > 2400) clearInterval(look);
    }, 250);
  }

  /* ---------- Progress bar and messages ---------- */
  function run(btn) {
    started = true;
    addStyles();
    var parent = btn.parentNode;

    var box = document.createElement('div');
    box.className = 'zki-prog';
    box.innerHTML =
      '<div class="zki-prog-bar"><div class="zki-prog-fill"></div></div>' +
      '<div class="zki-prog-msg" aria-hidden="true"><span class="zki-text"></span>' +
      '<span class="zki-dots"><span>.</span><span>.</span><span>.</span></span></div>';
    parent.insertBefore(box, btn.nextSibling);

    var fill = box.querySelector('.zki-prog-fill');
    var msg = box.querySelector('.zki-prog-msg');
    var text = box.querySelector('.zki-text');
    var t0 = Date.now();
    var i = 0;

    text.textContent = MESSAGES[0];

    // The block may swap in a fresh copy of the button, so find it again each time.
    function currentButton() {
      if (btn.isConnected) return btn;
      return parent.querySelector('a') || btn;
    }

    var finished = false;
    var rotate = setInterval(function () {
      msg.classList.add('zki-fade');
      setTimeout(function () {
        if (finished) return;              // ready already: don't overwrite the ready message
        i = (i + 1) % MESSAGES.length;
        text.textContent = MESSAGES[i];
        msg.classList.remove('zki-fade');
      }, 350);
    }, SECONDS_PER_MESSAGE * 1000);

    var check = setInterval(function () {
      var secs = (Date.now() - t0) / 1000;
      // Fills quickly at first, about 80% by 30 seconds, then creeps (never reaches the end by itself).
      fill.style.width = (92 * (1 - Math.exp(-secs / 18))).toFixed(1) + '%';

      var b = currentButton();
      if (has(b, LOADING_WORDS)) return;   // still getting ready

      finished = true;
      clearInterval(rotate);
      clearInterval(check);
      setTimeout(fitFooter, 50);
      if (has(b, INBOX_WORDS)) {          // gave up: remove the bar; the inbox panel takes over
        box.parentNode && box.parentNode.removeChild(box);
        return;
      }
      fill.style.width = '100%';           // ready
      box.classList.add('zki-done');
      msg.classList.remove('zki-fade');
      msg.removeAttribute('aria-hidden');
      text.textContent = READY_MESSAGE;
    }, 250);
  }

  // Wait up to 5 seconds for the button to show its "getting ready" words, then start the bar.
  function init() {
    setupFooter();
    watchForInbox();
    var tries = 0;
    var look = setInterval(function () {
      tries++;
      var btn = document.querySelector('a[href="' + BUTTON_HREF + '"]');
      if (btn && has(btn, LOADING_WORDS) && !started) { clearInterval(look); run(btn); }
      else if (tries > 50) clearInterval(look);
    }, 100);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();