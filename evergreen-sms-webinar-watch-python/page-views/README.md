# Registration, sales and "try again" page blocks

Small blocks of JavaScript that show nothing on the page. Two count
visits for the conversion KPIs (the registration one also passes the
visit's UTMs to Kit and keeps the email for the thank-you page). The other
two make the "try again" pages' buttons work.

| File | Goes on | What it does |
|---|---|---|
| `registration-page.js` | the registration page | 1. logs `registration_page_view`, with any UTMs in the address<br>2. puts the UTMs into the Kit form as hidden fields, so the registration function can copy them onto the `registered` row (`direct` for any not in the address)<br>3. when the form is sent, keeps the email address in that browser tab for the thank-you page |
| `sales-page.js` | the sales page | logs `sales_page_visit`: under the subscriber when the address has `?indiv_token=`, anonymously when it doesn't. Also reports each buy button click (`cta_click` with the offer) to `/sales-click` |
| `replay-try-again-page.js` | the replay "try again" page (`watch-expired-error-url`) | points every button or link whose address ends in `#watch-again` at the watch function's `/watch-expired`, with the page's `indiv_token`. Logs nothing |
| `thank-you-page.js` | the thank-you page | greys out every button or link whose address ends in `#start-watching`, asks the watch function's `/watch-link` every few seconds for this registrant's personal watch link, and puts it on the button once their watch timer has started. Gives up after 3 minutes, or at once if the email wasn't kept, and says the link is in their inbox. Logs nothing itself |
| `thank-you-progress-messages.js` | the thank-you page, pasted **below** `thank-you-page.js` | add-on that only reads the `#start-watching` button's words. While it says "Getting your viewing link ready", shows a yellow progress bar and pony messages under it; when ready, "All tacked up! Click Watch Now to start watching." When the button says "on its way to your inbox", shows the hidden inbox panel (`thank-you-inbox-panel.html`). Also stretches the last section so the footer sits at the bottom of a laptop screen (it skips fixed layers such as the cookie banner's). No settings to fill in; the messages, ready text and button words are at the top. Logs nothing |
| `thank-you-inbox-panel.html` | the thank-you page, in a **Custom Code block** in its own section (padding 0) under the button's section | the "your link is in your inbox" help panel (Derek's wording, with Jo's live heading and intro of 10 Dec). Starts hidden (`id="zki-inbox-help"`, `display:none`); `thank-you-progress-messages.js` shows it. HTML, not a script, so it isn't pasted into Custom Javascript |
| `buy-try-again-page.js` | the buy "try again" page (`buy-fallback-url`) | points every button or link whose address ends in `#buy-again` at the watch function's `/buy`, with the page's `indiv_token`; with no token, at the registration page. Logs nothing |
| `go-page.js` | the email link redirect page, `/go` | sends the browser straight on to the watch function's `GET /go` with the same query string (`to`, `indiv_token`, UTMs). Every Countdown Hero link in the evergreen emails goes through it. Does nothing in Kajabi's editor. Logs nothing |
| `link-try-again-page.js` | the email link "try again" page (`go-error-url`) | points every button or link whose address ends in `#link-again` at the watch function's `/go`, with the page's query string. Logs nothing |

The page view calls go to the watch function's `POST /page-view` and only
write to the event log, never to Kit (see the function's
[README](../README.md#page-views)). The UTMs reach Kit through the form itself.

## Where to paste them

All the files are plain JavaScript, with **no script tags**. Paste the whole file
into the page's **settings → Custom Code → Custom Javascript**: Kajabi adds the
script tags itself. (If you'd rather use a Custom Code *block* in the page
content, add an opening and a closing script tag around it.) Then fill in the
`SETTINGS` section, save and publish.

The script tag rule matters: a script tag inside a script tag ends it early,
and the block silently never runs. The tests check these files never contain one.

## Settings

| Setting | In | What to put |
|---|---|---|
| `PAGE_VIEW_URL` | registration, sales | the watch function's Function URL followed by `page-view`, e.g. `https://abc123….lambda-url.eu-north-1.on.aws/page-view` (the watch page uses the same URL followed by `milestone`) |
| `OFFERS` | sales | each checkout's offer code (the part after `/offers/` in the buy buttons' links) and which offer it is, `full` or `6pay`. The buy click address is worked out from `PAGE_VIEW_URL` (`…/sales-click`) |
| `WATCH_EXPIRED_URL` | replay try again | the watch function's Function URL followed by `watch-expired` |
| `BUY_URL` | buy try again | the watch function's Function URL followed by `buy` |
| `NO_TOKEN_URL` | buy try again | the registration page's address |
| `GO_URL` | email link redirect, email link try again | the watch function's Function URL followed by `go` |
| `WATCH_LINK_URL` | thank-you | the watch function's Function URL followed by `watch-link` |
| `WAITING_TEXT`, `GAVE_UP_TEXT` | thank-you | what the button says while waiting, and if the link can't be got there (it's in their email either way) |
| `KIT_FIELDS` | registration | the **keys** of the four Kit custom fields holding the UTM source, medium, campaign and content: the key text, **not** the field's ID number, which Kit silently ignores. The same four keys, in the same order, as `/zki/evergreen-registration/utm-fields` in Parameter Store |

## The registration page

**The Kit form** can be Kit's JavaScript embed (the one-line script). The
block waits for Kit to draw the form, then adds the four hidden fields, and
checks them again as the form is sent.

**UTMs:** `utm_source`, `utm_medium`, `utm_campaign` and `utm_content` from
the page address. Any that are missing are sent to Kit as `direct`, so a
value from an earlier registration is never left behind and counted again.
The page view row only gets the UTMs that were really in the address.

**The email hand-off:** as the form is sent, the email address is kept in the
browser's session storage for that tab, under `registration_email`. Kit's
redirect to the thank-you page happens in the same tab, so the thank-you page
can read it. It's gone when the tab is closed. (The thank-you page lookup that
uses it is a later step.)

**Links to the registration page** should carry UTMs, e.g. in a Meta ad's URL
parameters: `utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.name}}&utm_content={{ad.name}}`.

## The sales page

On the sales page, the block sits alongside the Countdown Hero code and doesn't
affect it.

**Links to the sales page** should carry the subscriber's token, so the visit
can be matched to them and their run:
- The watch page buy button adds it automatically.
- In Kit emails (the cart sequence), end the link with
  `?indiv_token={{ subscriber.indiv_token }}`. Adding
  `&utm_source=kit&utm_medium=email&utm_campaign=cart&utm_content=cart_1`
  (cart_2, cart_3…) as well records which email brought them back.

**Buy buttons:** any link whose address contains `/offers/<code>` for a code
in `OFFERS` is reported when clicked; the link itself is left alone. Kajabi's
page dropdown links (`/resource_redirect/offers/<code>`) and direct checkout
links (`/offers/<code>/checkout`) both work. Links to other offers aren't
reported. If an offer changes, update `OFFERS`.

## The replay "try again" page

The watch function sends people here only when Kit didn't answer at the moment
their watch window ended (see the function's
[README](../README.md#when-the-watch-window-ends)). Add an ordinary Kajabi
button and set its link to `#watch-again`. The block replaces that link with
`/watch-expired?indiv_token=…`, using the token in the page's own address, so
one click asks Kit again. With no token in the address, the button goes to
`/watch-expired` without one, which sends them to the expired page.

To test it: open the page with `?indiv_token=TOKEN` (the test subscriber's
token) and click the button. You should end up where the watch function would
send them: the replay copy if their cart is open, otherwise the expired page.

## The thank-you page

Add an ordinary Kajabi button with the words you want once it's ready (e.g.
"Start watching now"), and set its link to `#start-watching`. Paste
`thank-you-page.js` into the page's Custom Javascript with `WATCH_LINK_URL`
filled in.

On the live page the button starts greyed out, showing `WAITING_TEXT`. When the
watch function says the link is ready (usually within a minute or two), the
button gets the personal watch link, its own words back, and opens in the same
tab. After 3 minutes without a link, or straight away if the email wasn't kept
(the thank-you page opened in a different tab, or browser storage blocked) or
the function replies `503` (its settings are broken), it shows `GAVE_UP_TEXT`
and stays greyed out.

When the link is ready the block swaps in a fresh copy of the button (same
look, same classes). Kajabi attaches its own click handler to `#` links as the
page loads, and that handler would otherwise go on cancelling the click after
the link has changed (found 21 Nov). In Kajabi's page editor the button is
left alone so you can edit it.

It relies on the registration page block keeping the email, so **Kit's form
must redirect to the thank-you page in the same tab**.

## The buy "try again" page

The watch function sends people here when they clicked the buy button but it
couldn't start their cart: Kit didn't give their email, or Countdown Hero
didn't accept the trigger (see the function's
[README](../README.md#the-buy-button)). It adds `?indiv_token=…` to this page's
address. Add an ordinary Kajabi button and set its link to `#buy-again`. The
block replaces that link with `/buy?indiv_token=…`, so one click tries again
and, if it works, lands on the checkout.

The buy button also sends people here, **without** a token, if the watch page's
token was missing or broken. Trying again can't help then, so the button goes
to `NO_TOKEN_URL` (the registration page, where re-entering their email resends
their viewing link). Word the page so it makes sense either way, e.g. "Something
went wrong opening the checkout. Please click below to try again."

To test it: open the page with `?indiv_token=TOKEN` (the test subscriber's
token) and hover over the button: its address should be the function's `/buy`
with that token. Click it: the checkout. Then open the page with no token: the
button's address is the registration page.

## Testing

Use a private window for each test, and the test subscriber's **current**
`indiv_token` from Kit. To check the event log: **DynamoDB** → **Explore
items** → `evergreen_events` → **Query** with the `subscriber_id` shown (tick
**Sort descending** to see the newest first).

### Page views

| # | Open | Query `subscriber_id` | Expect |
|---|---|---|---|
| 1 | the registration page with `?utm_source=test&utm_campaign=pv_test` | `registration_page` | a `registration_page_view` row with `utm_source` `test` and `utm_campaign` `pv_test` |
| 2 | the registration page with no `?…` | `registration_page` | another row, with no `utm_` attributes |
| 3 | the sales page with `?indiv_token=TOKEN` | the test subscriber's ID | a `sales_page_visit` row with `token_status` `valid`. Their Kit tags are unchanged |
| 4 | the sales page with no `?…` | `sales_page` | a row with `token_status` `missing` |
| 5 | the sales page with `?indiv_token=` and the token with one letter changed | `sales_page` | a row with `token_status` `invalid` |
| 6 | the watch page's buy button (after reaching the pitch) | the test subscriber's ID | the **checkout** opens. A `cta_click` row, and **no** `sales_page_visit` row: the buy button goes straight to checkout, so the sales page is only reached from the cart emails' links |

### UTMs and the email hand-off

| # | Do | Expect |
|---|---|---|
| 7 | Open the registration page with `?utm_source=test&utm_medium=spike&utm_content=ad_1` and register the test subscriber | **Kit:** their four UTM fields read `test`, `spike`, `direct`, `ad_1`. **Event log:** their new `registered` row has the same four as `utm_source`, `utm_medium`, `utm_campaign` (`direct`), `utm_content` |
| 8 | On the thank-you page that opens, open the browser's developer tools → **Console**, type `sessionStorage.getItem("registration_email")` and press Enter | the email address you registered with |
| 9 | Open the registration page with no `?…` and register again | Kit's four fields all read `direct`, and so does the new `registered` row |

**If the UTMs don't reach Kit** (test 7): in developer tools → **Elements**,
search for `fields[` inside the form. The four hidden fields should be there,
named with the field **keys** (`fields[some_key]`). Names with numbers in
(`fields[1234567]`) mean `KIT_FIELDS` has the ID numbers instead of the keys.
If the names are keys but Kit's fields stay empty, Kit's form isn't accepting extra
fields, and we'll need the fallback (the page sends the UTMs to Lambda itself).

**If no row or call appears at all:** developer tools → **Network**, reload,
and click the `page-view` request.
- `200`: it was logged; check you're querying the right `subscriber_id`.
- `403`: the page isn't on the `allowed-origin` website.
- `404`: `PAGE_VIEW_URL` has a double slash (`…on.aws//page-view`).
- `400`: the block has been edited outside `SETTINGS`; paste it in again.
- No `page-view` request at all: the block isn't on the published page,
  `PAGE_VIEW_URL` is wrong, or it was pasted with extra script tags.
- In the **Console** tab, a "CORS" error means the Function URL's CORS setting
  doesn't list this website.

## After testing

Test rows would be counted in the KPIs. Either delete them (in Explore items,
tick the rows → **Actions** → **Delete items**), or leave them: the
`utm_campaign` `pv_test`, the `utm_medium` `spike` and the test subscriber's
ID make them easy to exclude.

Your own visits to the live pages are counted too. At normal traffic levels
that's too few to matter.
