# evergreen-sms-webinar-watch (Python)

Records how far each viewer gets through the evergreen SMS webinar. The watch
page calls it at each milestone. Every milestone is written to the DynamoDB
event log, and the important ones are also recorded in Kit.

It also counts visits to the registration page and the sales page
([Page views](#page-views) below). Those only go to the event log, never to Kit.

Both watch pages check their token with this function before showing the
video ([The watch page token check](#the-watch-page-token-check) below): a
missing or invalid token sends the visitor to the registration page instead.

The watch page's buy button is a link to this function too
([The buy button](#the-buy-button) below): it swaps the token for the email,
starts the Countdown Hero cart timer and sends the browser on to checkout.

The thank-you page's "Start watching now" button gets its link from this
function too ([The thank-you page's watch link](#the-thank-you-pages-watch-link)
below), once the new registrant's watch timer has started.

When the watch window runs out, the watch timer's expired redirect comes here
as well ([When the watch window ends](#when-the-watch-window-ends) below): anyone
whose cart is still open goes back to the replay, everyone else to the expired page.

New for the evergreen funnel. The page can't choose which tag to apply, so it
can never apply a purchase tag or anything else. (The WordPress plugin's `/kit/`
and `/kittag/` replay endpoints are separate and not yet migrated; see the main README.)

```mermaid
flowchart TD
    Page["Watch page<br/>(allowed website)"] -->|"1. POST /milestone<br/>token + milestone"| Fn
    Views["Registration and<br/>sales pages"] -->|"POST /page-view<br/>log only"| Fn
    Views -->|"POST /sales-click<br/>buy clicks"| Fn
    Page -->|"on load:<br/>POST /watch-view"| Fn
    Thanks["Thank-you page"] -->|"every few seconds:<br/>POST /watch-link"| Fn
    Page -->|"buy button:<br/>GET /buy?indiv_token="| Fn
    Fn -->|"POST the email:<br/>starts the cart timer"| CH["Countdown Hero"]
    Fn -->|"302 to checkout"| Checkout["Kajabi checkout"]
    WT["Watch timer<br/>runs out"] -->|"GET /watch-expired?indiv_token="| Fn
    Fn -->|"cart open: 302 to the replay copy<br/>no cart: 302 to the expired page"| CH
    subgraph AWS
        Fn["Lambda: page mode<br/>checks token + website"]
        Job["Lambda: job mode<br/>(background run)"]
        DB[("DynamoDB<br/>evergreen_events")]
        SNS["SNS topic"]
    end
    Fn -->|"2. write event row"| DB
    Fn -->|"3. reply 200"| Page
    Fn -->|"4. started / reached_pitch / cta_click only"| Job
    Job -->|"5. tag; +1 to watch count,<br/>once per run"| Kit["Kit API v4"]
    Job -->|"find start of latest run,<br/>mark it counted"| DB
    Job -. "Kit busy: automatic retries<br/>still failing: email" .-> SNS
```

## Milestones

| Milestone | When the page sends it | Kit | Event log |
|---|---|---|---|
| `started` | 30 seconds actually played, so auto-play alone doesn't count | tag `started-tag-id` | ✅ |
| `progress` | the video **plays across** 10:00, 20:00, 30:00… (not when dragged past): `minute` 10, 20, 30… | nothing | ✅ with the minute |
| `reached_pitch` | the position reaches the pitch, however they got there | **only if they watched properly** (below): tag `watched-tag-id`, then add 1 to `watch-count-field`, **once per run** | ✅ with `qualified` |
| `cta_click` | no longer sent by the page: the buy button goes to [`GET /buy`](#the-buy-button), which logs `cta_click` itself. Still accepted from an old copy of the page | tag `clicked-tag-id` | ✅ |

The page sends:

```json
{ "token": "<indiv_token>", "milestone": "started" }
{ "token": "<indiv_token>", "milestone": "progress", "minute": 20 }
{ "token": "<indiv_token>", "milestone": "reached_pitch" }
```

The page itself is in [`watch-page/`](watch-page/), with its own README.

The replies are:
- `200`: recorded.
- `400`: unknown milestone, or a minute that isn't 10, 20, 30… up to 240.
- `403`: invalid token, or a call from another website.
- `503`: temporary problem. Details are emailed to admin.

## Page views

The registration page and sales page each have a tiny block (in
[`page-views/`](page-views/), with its own README) that calls `POST /page-view`
once per page load:

```json
{ "page": "registration", "utm_source": "meta", "utm_campaign": "..." }
{ "page": "sales", "token": "<indiv_token>", "utm_source": "email" }
```

| Page | Row logged | Under `subscriber_id` | Extra attributes |
|---|---|---|---|
| `registration` | `registration_page_view` | `registration_page` (visitors haven't registered yet) | UTMs |
| `sales`, good token | `sales_page_visit` | the subscriber | `token_status` = `valid`, UTMs |
| `sales`, no token | `sales_page_visit` | `sales_page` | `token_status` = `missing`, UTMs |
| `sales`, bad token | `sales_page_visit` | `sales_page` | `token_status` = `invalid`, UTMs |

- **UTMs:** `utm_source`, `utm_medium`, `utm_campaign` and `utm_content` from
  the page's own address. Each is kept if it's printable text of up to 100
  characters, and left out otherwise. This gives registration page conversion
  **by source** once registrations carry their UTMs too.
- **Every load counts.** There's no visitor ID or cookie, so the log's
  registration page conversion is the low estimate (GA4's is the high one).
- **Sales visits without a usable token still count**, so a cart email link
  that's missing its token shows up as `missing` instead of disappearing. A bad
  token isn't emailed to admin: an old link is expected now and then.
- **No token is needed for the registration page**, so anyone could call it
  directly and inflate the view count. The website check stops other sites'
  pages; the worst case is a wrong metric, never a wrong tag (accepted 9 Nov).
- Replies: `200` logged; `400` unknown page or bad body; `403` another website;
  `503` the log couldn't be written (admin is emailed).

## Sales page buy clicks

The sales page's 8 buy buttons link straight to the two checkouts. The sales
page block reports a click before the checkout opens, without holding it up
(`fetch` with `keepalive`), to `POST /sales-click`:

```json
{ "token": "<indiv_token>", "offer": "full" }
```

| Call | Row logged | Under `subscriber_id` | Extra attributes | Kit |
|---|---|---|---|---|
| good token | `cta_click`, source `sales_page` | the subscriber | `offer` | adds the clicked tag in the background, as a watch page click does |
| no token | `cta_click`, source `sales_page` | `sales_page` | `offer`, `token_status` = `missing` | nothing |
| bad token | `cta_click`, source `sales_page` | `sales_page` | `offer`, `token_status` = `invalid` | nothing |

- `offer` must be `full` or `6pay`; anything else gets `400` and nothing is logged.
- The block reports each offer at most once per page load; reports count people.
- Watch page clicks (through `/buy`) are unchanged: `source` `watch_page`, no `offer`
  (they go to the 6-pay checkout).
- Replies: `200` logged; `400` unknown offer or bad body; `403` another website;
  `503` the log couldn't be written or the Kit job couldn't start (admin is emailed).

A blank or non-numeric watch count counts as 0. The tag IDs, field name and
allowed website all come from Parameter Store (step 2 below), so none of them
appear in the code or this guide.

## The watch page token check

Countdown Hero lets someone onto a watch page using the email in its `cdt`
parameter, but this function only knows people by their `indiv_token`. A watch
page with a missing or broken token would play the video while recording
nothing: no "watched" tag, so no cart. So the watch page block keeps the video
hidden and, as soon as the page loads, sends:

```json
POST /watch-view
{ "token": "<indiv_token>" }
```

| Token | Reply | Logged | Admin emailed | The page |
|---|---|---|---|---|
| good | `200` | `watch_page_view` under the subscriber | no | shows the video |
| missing or not valid | `403` with `{"redirect": <bad-link-url>}` | `watch_page_view` under `watch_page`, `token_status` `missing` or `invalid` | **yes** | goes to `bad-link-url` (the registration page: re-registering resends the confirmation with a good link) |
| call from another website | `403`, no redirect | — | no | shows the video |
| the event log fails | as above (a good token still gets `200`) | — | yes | as above |
| settings can't be loaded | `503` | — | yes | shows the video |

The page only leaves when the reply is a `403` **with** a redirect. If the
function can't be reached, replies with anything else, or hasn't answered
within 5 seconds, the video is shown anyway: a problem on our side never stops
a real viewer. Inside Kajabi's page editor (a frame) the check is skipped, so
the page can still be edited. Never calls Kit.

Someone who shares the **whole** address (with their own `cdt` and token) still
shares their viewing until their own deadline, and the viewing is logged as
theirs. Only a login could stop that; accepted 19 Nov.

## The thank-you page's watch link

The thank-you page's "Start watching now" button opens the watch page straight
away, without waiting for the confirmation email. The page only knows the email
just registered (the registration page block keeps it in that browser tab), and
the personal link only works once the watch timer has started, usually a minute
or two after registering. So the thank-you page block asks every few seconds:

```json
POST /watch-link
{ "email": "<the email just registered>" }
```

and gets `{"ready": false}` until **all** of these are true:

1. Kit has an active subscriber with that email.
2. They have a `registered` row from the **last 15 minutes**, and the
   registration function has recorded `new_run` on it.
3. **New run:** `expires-field` holds a deadline at least 95 hours after that
   registration, so it's this run's watch timer, not one left from an earlier run.
   **Re-registered during a run:** their timer is already running, so this check is skipped.
4. Their `indiv_token` field checks out as theirs.

Then the reply is `{"ready": true, "link": "…"}`: `watch-link` with their email
and `indiv_token`, the same link as in their confirmation email, and a
`watch_link_given` row is logged under the subscriber (source `thank_you_page`).

| Situation | Reply | Logged | Admin emailed |
|---|---|---|---|
| ready | `200`, `ready` true with the link | `watch_link_given` | no |
| unknown email, no registration in the last 15 minutes, timer not started yet, Kit or the event log didn't answer | `200`, `ready` false (all the same) | — | no |
| ready apart from a missing or broken `indiv_token` or email in Kit | `200`, `ready` false | — | **yes** |
| not an email | `400` (the page stops asking) | — | no |
| call from another website | `403` | — | no |
| settings can't be loaded | `503` | — | yes |

**Same reply whatever the reason**, so the page can't be used to find out
whether an email is on the list. The 15-minute limit means only someone who has
just registered gets a link this way. **Accepted 21 Nov:** someone who registers
*another person's* email gets that person's link straight away instead of it
only reaching their inbox (the harm is small: watching as them, or starting
their cart early).

Countdown Hero writes the deadline in UK time without saying so. Check 3 reads
it as UTC, which is the same in winter and an hour later in summer, so a new
run's deadline (about 96 hours on) always passes and an earlier run's
(at most an hour or so after the registration) never does.

The email is never logged or stored. The subscriber ID found for it is kept in
the function's memory while it stays warm, so the page's repeat asks cost one
Kit call each, not two.

## The buy button

Countdown Hero keys each cart timer on the subscriber's **email**, but the watch
page only knows the `indiv_token`. So the buy button is a plain link to

```
GET https://…lambda-url….on.aws/buy?indiv_token=<indiv_token>
```

and the function:

1. reads the subscriber from the token;
2. logs `cta_click` and adds the "clicked buy" tag in the background, exactly as the milestone did;
3. asks Kit for the subscriber's email (up to two tries of 4 seconds);
4. POSTs `{"subscriber": {"email_address": "<email>"}}` to `cart-trigger-endpoint`
   (up to two tries of 4 seconds; any `2xx` reply counts). Countdown Hero starts
   the cart timer, or keeps one that's already running (first trigger wins), and
   does its "on trigger" actions: adds the cart-window tag and writes the deadline;
5. redirects the browser (`302`) to `checkout-url`.

A `429`, `5xx` or network error from Countdown Hero is tried once more; any
other reply isn't. Sending the trigger twice is harmless.

| Problem | Where the browser goes | Logged | Admin emailed |
|---|---|---|---|
| none | checkout (`checkout-url`) | `cta_click` under the subscriber | no |
| Kit busy, broken or unreachable twice, or no usable email | `buy-fallback-url` **with `indiv_token`** | `cta_click` under the subscriber | yes |
| Countdown Hero doesn't accept the trigger | `buy-fallback-url` **with `indiv_token`** | `cta_click` under the subscriber | yes |
| token missing or not valid | `buy-fallback-url` (no token) | `cta_click` under `buy_button`, `token_status` `missing` or `invalid` | no |
| the event log or the background tag job fails | checkout (the sale isn't stopped) | — | yes |
| settings can't be loaded | an error (`503`) | — | yes |

`buy-fallback-url` is a small page with a "try again" button. Its block,
[`page-views/buy-try-again-page.js`](page-views/), points the button back at
`/buy` with the page's `indiv_token`, so one click tries again; with no token it
goes to the registration page instead. The email is never logged or stored,
and neither is Countdown Hero's reply. It's a link, not a script call, so
there's no website check: a token only ever starts its own subscriber's cart.
Replies are marked `Cache-Control: no-store` so a browser never reuses an old
redirect. The checkout address itself isn't protected by the timer, so someone
who keeps it can still buy after the deadline (accepted 19 Nov).

## When the watch window ends

The watch page is protected by the watch Countdown Hero, which runs for the watch
window. The cart can open late in that window and outlast it, and someone in
their cart should still be able to rewatch. So the watch timer's **Expired
Offer Page** is set to

```
https://…lambda-url….on.aws/watch-expired
```

Countdown Hero passes on the watch page's query string, so the request arrives
with `indiv_token` (plus Countdown Hero's own `email`, `v` and `hero`, which are
ignored: an email anyone could type is never trusted, only the token). The function:

1. reads the subscriber from the token;
2. asks Kit for their tags (up to two tries of 4 seconds), looking for `in-cart-tag-id`;
3. **with the tag:** asks Kit for their email the same way, then redirects to
   `cart-watch-link` (the **cart** Countdown Hero's page link for a second copy
   of the watch page), with `{email}` replaced and `indiv_token` added.
   Countdown Hero opens the copy with the **cart** countdown on it, and when the
   cart ends, the cart timer sends them to the expired page itself;
4. **without it:** redirects to `expired-url`.

| Situation | Where the browser goes | Logged (`watch_expired_redirect`) | Admin emailed |
|---|---|---|---|
| cart open | the replay copy (`cart-watch-link`) | `outcome` `cart`, under the subscriber | no |
| no cart | `expired-url` | `outcome` `expired`, under the subscriber | no |
| token missing or not valid | `expired-url` | `outcome` `expired`, under `watch_expired`, `token_status` `missing` or `invalid` | no |
| Kit busy, broken or unreachable twice, or no usable email | `watch-expired-error-url` with `indiv_token` added | `outcome` `error`, under the subscriber | yes |
| the event log fails | as above (the redirect isn't stopped) | — | yes |
| settings can't be loaded | an error (`503`) | — | yes |

`watch-expired-error-url` is a small Kajabi page with a button. Its block
([`page-views/replay-try-again-page.js`](page-views/)) points the button back
at `/watch-expired` with the same token, so one click tries again.

The function only reads from Kit here; it never tags. The cart tag is removed
by Kit's own 96-hour automation, which can be a minute or two off Countdown
Hero's clock: either they reach the expired page a minute early, or the cart
timer sends them there from the replay copy. The `cart` rows show how many
people come back to the replay after their watch window has ended.

## Email links: `GET /go`

Microsoft (Hotmail/Outlook) files an email in Junk when its link points at
Countdown Hero with the subscriber's email address in it (tested 3 Dec 2026:
the confirmation email went to Junk with the Countdown Hero link and to the
inbox with a link to our own website). So every Countdown Hero link in the
evergreen emails goes through a small redirect page on our own website, `/go`,
whose block (`page-views/go-page.js`) sends the browser straight on to this
function with the same query string:

```
GET /go?to=watch&indiv_token=<indiv_token>&utm_source=kit&utm_medium=email&utm_campaign=evergreen&utm_content=eg-confirm
```

| `to` | Goes to | Setting |
|---|---|---|
| `watch` | the watch timer, watch page A (the workshop) | `watch-link` |
| `rewatch` | the cart timer, watch page B (the replay during the cart) | `cart-watch-link` |
| `sales` | the cart timer, the sales page | `sales-link` |

The function reads the subscriber from the token, asks Kit for their email
(twice, briefly), and redirects to that Countdown Hero link with `{email}`
filled in, `indiv_token` added, and the four UTMs passed on (Countdown Hero
passes the query string on to our page).

| What arrives | Where the browser goes | Admin emailed? |
|---|---|---|
| good token, known `to` | the Countdown Hero link | no |
| unknown or missing `to`, or a missing or invalid token | `bad-link-url` (the registration page) | yes: the email's link is wrong |
| Kit busy or broken twice, or no usable email | `go-error-url` with the same query string | yes |

**It logs nothing in the event log, and never tags.** Link scanners (Microsoft's
especially) open links before the person does, so the visit is counted by the
page it lands on: the watch page's `watch_page_view`, and the sales page's
`sales_page_visit` (with the UTMs). The email is never logged or stored.

## Watched properly ("qualified")

The watch page only sends a `progress` mark when the video actually plays
across it, not when someone drags past it. When `reached_pitch` arrives, the
background job counts the **distinct** `progress` minutes logged since the start
of the subscriber's **current run**, from any visit and any device.

- The marks required are every 10-minute mark at or before `pitch-second`
  (pitch at 72:09 → 10, 20 … 70: seven marks).
- Up to `allowed-missing-marks` of them may be missing (e.g. 1: six of seven
  is enough), so someone can skip a stretch they've seen before.
- The `reached_pitch` row is marked `qualified` true or false, with
  `missing_marks` listing any that were missing.
- **Qualified:** "watched" tag, watch count (once per run), and the cart starts.
- **Not qualified:** no tag and no count. The page still shows the buy button,
  and clicking it starts the cart (the button is the Countdown Hero trigger link,
  via [`/buy`](#the-buy-button)).
- **No run on record:** can't qualify; logged as not qualified, and admin is emailed.

Someone who drags to the pitch, then later goes back and watches the missing
stretches, qualifies on their next `reached_pitch`.

## The watch count: once per run

A **run** is one watch-and-purchase window: the watch window, then the cart
window that opens on reaching the pitch. A run starts with a registration made
while no window was open; `evergreen-sms-webinar-registration` marks that
`registered` row `new_run = true`. Re-registering while a window is open
doesn't start a new run.

The watch count means "how many runs they watched to the pitch", e.g. before
buying. It can never exceed the registration count, which counts runs started.

- **Every `reached_pitch` is logged**, re-watches included, so returning viewers
  stay visible in the event log. The tag is added every time too (harmless).
- **The count goes up once per run.** The background job finds the latest
  `registered` row with `new_run = true` and marks it `pitch_counted_at`.
  DynamoDB accepts only the first mark, so a re-watch during the open cart, a
  second browser tab or a retried job can't count twice. Only the call that
  made the mark adds 1.
- **If Kit is busy** when saving the count, the mark is removed again, so
  Lambda's automatic retry can count it.
- **Only qualified pitches count** (see above).

## The event log: table `evergreen_events`

| Attribute | Example | |
|---|---|---|
| `subscriber_id` | `1234567890` | partition key |
| `event_at` | `2026-11-06T14:12:03.123Z#a1b2c3` | sort key: UTC time, plus a random suffix so two events in the same millisecond don't collide |
| `subscriber_id` (page views) | `registration_page`, `sales_page`, `buy_button`, `watch_expired`, `watch_page` | anonymous page views (see [Page views](#page-views)), and buy clicks, watch window expiries or watch page loads with a missing or invalid token |
| `event` | `started`, `progress`, `reached_pitch`, `cta_click`, `registration_page_view`, `sales_page_visit`, `watch_expired_redirect`, `watch_page_view` | |
| `minute` | `20` | `progress` only |
| `qualified` | `true` | `reached_pitch` only: whether they watched properly |
| `missing_marks` | `[70]` | `reached_pitch` only: the required marks they hadn't played through |
| `source` | `watch_page`, `registration_page`, `sales_page`, `buy_button`, `watch_expired` | |
| `outcome` | `cart`, `expired`, `error` | `watch_expired_redirect` only: where they were sent |
| `utm_source`, `utm_medium`, `utm_campaign`, `utm_content` | `meta` | page views only, when the address had them |
| `token_status` | `valid`, `missing`, `invalid` | `sales_page_visit`, and anonymous `cta_click`, `watch_expired_redirect` and `watch_page_view` rows (`missing` or `invalid`) |
| `pitch_counted_at` | `2026-11-07T10:20:01+00:00` | on `registered` rows only: set when that registration's watch has been counted |

The index `by_event` (partition `event`, sort `event_at`) answers "all `started` events between two dates". Rows
contain Kit subscriber IDs only, never email addresses. Registrations come
from `evergreen-sms-webinar-registration`; later steps add purchases to the same table.

**Sales page visitors:** count distinct `subscriber_id`s over `sales_page_visit`
rows with `token_status` = `valid`. The anonymous `sales_page` rows can't be
matched to a person or a run; watch their number for broken links.

**Drop-off curve:** count *distinct* `subscriber_id`s per `minute` over the
`progress` rows. Someone who re-watches logs the same minutes again.

## Files

| File | What it is |
|---|---|
| `lambda_function.py` | The function |
| `kit_token.py` | Reads tokens. Identical to the copy in `kit-set-indiv-token-python`: keep them the same |
| `test_lambda_function.py` | Tests (`python3 -m unittest -v`). No AWS or Kit needed. The event log tests also need `pip install "moto[dynamodb]"`, and are skipped without it |
| `watch-page/watch-page.html` | The watch page block: token check, video, tracking and buy button. Paste into a Kajabi Custom Code block |
| `watch-page/README.md` | How the page works, its settings, and how to test it in a browser |
| `page-views/registration-page.js` | Registration page block: page view counter, UTMs into the Kit form, email hand-off. Paste into the page's Custom Javascript |
| `page-views/sales-page.js` | Sales page visit counter and buy click reporter. Paste into the page's Custom Javascript |
| `page-views/replay-try-again-page.js` | For the replay "try again" page: points its button back at `/watch-expired` with the token. Paste into the page's Custom Javascript |
| `page-views/buy-try-again-page.js` | For the buy "try again" page: points its button back at `/buy` with the token (or the registration page without one). Paste into the page's Custom Javascript |
| `page-views/README.md` | How to add the blocks and test them |

It needs the same `cryptography-py313-arm64` layer as `kit-set-indiv-token`.

---

## Setting it up

Work in the same AWS region as your other functions and parameters throughout.
Below, replace `REGION` with it, e.g. `eu-west-2`.

### 1. Check the concurrency quota

Search for **Service Quotas** → **AWS services** → **AWS Lambda** → **Concurrent executions**.
Note the **Applied account-level quota value**. 1,000 is the usual default, and anything from 100 up is fine.
You've reserved 10 for `kit-set-indiv-token` and will reserve 10 here, and AWS always keeps at least 100 unreserved.

### 2. Add this function's settings to Parameter Store

Nothing specific to the business is in the code. Create these parameters
in **Systems Manager → Parameter Store**, each with **Tier: Standard** and
**Type: String** (they aren't secrets):

| Name | Value |
|---|---|
| `/zki/evergreen-watch/allowed-origin` | The watch page's website, e.g. `https://www.example.com` (https, no trailing path) |
| `/zki/evergreen-watch/started-tag-id` | ID of the Kit tag for "started watching" |
| `/zki/evergreen-watch/watched-tag-id` | ID of the Kit tag for "reached the pitch" |
| `/zki/evergreen-watch/watch-count-field` | Key of the Kit custom field holding the lifetime watch count |
| `/zki/evergreen-watch/clicked-tag-id` | ID of the Kit tag for "clicked the buy button" |
| `/zki/evergreen-watch/pitch-second` | When the pitch starts, in seconds (e.g. 4329 for 72:09). **Must match `T_PITCH` in the watch page**: change both together |
| `/zki/evergreen-watch/allowed-missing-marks` | How many 10-minute marks before the pitch may be missing, e.g. `1` |
| `/zki/evergreen-watch/checkout-url` | The evergreen offer's **checkout** address, where the buy button sends people once their cart timer has started. Must start with https |
| `/zki/evergreen-watch/cart-trigger-endpoint` | The cart Countdown Hero's trigger address that accepts a POST: the trigger link **without** the `/email` on the end (the email goes in the body). Must start with https and must not contain `{email}` |
| `/zki/evergreen-watch/buy-fallback-url` | The buy "try again" page, for when the cart can't be started (its block sends them back to `/buy`). Must start with https and have no `#` |
| `/zki/evergreen-watch/in-cart-tag-id` | ID of the Kit tag for "cart window open" |
| `/zki/evergreen-watch/cart-watch-link` | The **cart** Countdown Hero's **page link** for the second copy of the watch page, with `{email}` typed where the email goes, e.g. `https://…/{email}`. Must start with https, contain `{email}` exactly once, and have no `#` |
| `/zki/evergreen-watch/expired-url` | The "this has expired" page |
| `/zki/evergreen-watch/watch-expired-error-url` | The replay "try again" page, for when Kit can't answer. Must start with https and have no `#` |
| `/zki/evergreen-watch/bad-link-url` | Where a watch page with a missing or invalid token sends the visitor: the registration page. Must start with https |
| `/zki/evergreen-watch/watch-link` | The **watch** Countdown Hero's **page link** for watch page A, with `{email}` typed where the email goes, e.g. `https://…/{email}`. The same link as in the confirmation email, up to and including the last `/`, then `{email}`. Must start with https, contain `{email}` exactly once, have no `#`, and not be the same as `cart-watch-link` |
| `/zki/evergreen-watch/expires-field` | **Key** of the Kit custom field Countdown Hero writes the deadline into (letters, digits and `_` only; not the field's ID number) |
| `/zki/evergreen-watch/sales-link` | The **cart** Countdown Hero's **page link** for the **sales page**, with `{email}` typed where the email goes, e.g. `https://…/{email}`. Used by `GET /go?to=sales`. Must start with https, contain `{email}` exactly once, have no `#`, and not be the same as `watch-link` or `cart-watch-link` |
| `/zki/evergreen-watch/go-error-url` | The email link "try again" page, for when Kit can't answer (its block sends them back to `/go`). Must start with https and have no `#` |

`buy-link` is no longer used: delete it once this version is live.

To find a tag's ID in Kit, open the tag: the ID is the number at the end of the
page address. A custom field's key is shown in Kit's custom field settings.

The function also uses the existing `/zki/kit-api-key` and `/zki/token-secret`.
If any of these is missing, or a tag ID isn't a number, the function refuses to
run and emails you the reason. Every call fails until it's fixed, so that email
comes **at most once every 10 minutes** from each running copy of the function,
not once per call (the full detail is in CloudWatch for every call).

To change a tag later, edit the parameter. The function reads its settings
once and keeps them, so then make any small change to the function (e.g.
set the timeout to 31 seconds and save) to make it pick up the new value.

### 3. Create the DynamoDB table

Go to **DynamoDB** → **Tables** → **Create table**:
- **Table name:** `evergreen_events`
- **Partition key:** `subscriber_id` (String)
- **Sort key:** `event_at` (String)
- **Table settings:** Customize settings → **Capacity mode: On-demand**. Leave everything else as default.

Click **Create table** and wait until its status is **Active**. Then add the index:
open the table → **Indexes** → **Create index**:
- **Partition key:** `event` (String)
- **Sort key:** `event_at` (String)
- **Index name:** `by_event`
- **Attribute projections:** All

### 4. Create the function

Go to Lambda → Create function → **Event Functions** → Author from scratch:
- **Name:** `evergreen-sms-webinar-watch`
- **Runtime:** **Python 3.13**
- **Architecture:** **arm64**

Then:
- **Code:** Upload from → .zip file → a zip of `lambda_function.py` and `kit_token.py` → Save (then Deploy if that button appears).
- **Layer:** Code tab → Layers → Add a layer → Custom layers → `cryptography-py313-arm64`, version 1.
- **General configuration:** set the timeout to **30 sec** and leave memory at 128 MB.
- **Environment variables:** `FAILURE_TOPIC_ARN` = your failure topic ARN.
  The other optional settings are listed at the top of `lambda_function.py`.

### 5. Permissions

Configuration → Permissions → role name → Add permissions → Create inline policy → JSON.
Replace `REGION` and `ACCOUNT` (3 places each) with your region and 12-digit account number, and paste in your SNS topic ARN:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "ssm:GetParameters",
      "Resource": "arn:aws:ssm:REGION:ACCOUNT:parameter/zki/*"
    },
    {
      "Effect": "Allow",
      "Action": ["dynamodb:PutItem", "dynamodb:Query", "dynamodb:UpdateItem"],
      "Resource": "arn:aws:dynamodb:REGION:ACCOUNT:table/evergreen_events"
    },
    {
      "Effect": "Allow",
      "Action": "lambda:InvokeFunction",
      "Resource": "arn:aws:lambda:REGION:ACCOUNT:function:evergreen-sms-webinar-watch"
    },
    {
      "Effect": "Allow",
      "Action": "sns:Publish",
      "Resource": "YOUR_FAILURE_TOPIC_ARN"
    }
  ]
}
```

Name the policy `evergreen-sms-webinar-watch-access`.

The function adds rows, reads one subscriber's history (`Query`) to find their latest registration, and sets or removes the `pitch_counted_at` mark (`UpdateItem`). It can't delete rows.

### 6. Retries, failure emails, concurrency

- **Asynchronous invocation:** retry attempts **2**, maximum age of event **1 h**.
- **Destinations:** Asynchronous invocation → On failure → SNS topic → your failure topic.
- **Timeout** (Configuration → General configuration): **30 seconds**. `/watch-expired` may ask Kit up to four times (two tries each for the tags and the email) at 4 seconds each.
- **Concurrency:** reserve **10**. Each call takes a fraction of a second, so 10 handles around 100 calls a second.

### 7. Function URL with CORS

Configuration → Function URL → Create:
- **Auth type:** NONE
- **Configure cross-origin resource sharing (CORS):** ✅ ticked
  - **Allow origin:** your website, exactly the same value as `allowed-origin`, with nothing else in the list
  - **Allow headers:** `content-type`
  - **Allow methods:** `POST`
  - **Max age:** `86400`
  - **Allow credentials:** off

Then, in **CloudShell**:

```
aws lambda add-permission --function-name evergreen-sms-webinar-watch --statement-id FunctionURLAllowPublicAccess --action lambda:InvokeFunctionUrl --principal "*" --function-url-auth-type NONE
```

```
aws lambda add-permission --function-name evergreen-sms-webinar-watch --statement-id FunctionURLInvokeAllowPublicAccess --action lambda:InvokeFunction --principal "*" --invoked-via-function-url
```

The watch page's endpoint is the Function URL followed by `milestone`, e.g.
`https://abc123….lambda-url.REGION.on.aws/milestone`. The registration and sales
pages use the same Function URL followed by `page-view`, and the watch pages'
token check uses it followed by `watch-view`. All these pages must be
on the `allowed-origin` website. The buy button uses the Function URL followed
by `buy`; the watch page works this out from its `MILESTONE_URL`. The watch
timer's expired page is the Function URL followed by `watch-expired`. Both are
links, so CORS doesn't apply to them and **Allow methods** stays `POST`.

---

## Test calls

Use a test subscriber whose latest registration **started a run** (a
`registered` row with `new_run` true; register them again with no window tags
if not), and their **current** `indiv_token` from Kit. Before you start, remove the
"started" and "reached the pitch" tags from them and note their watch count.

In Postman, POST to `…on.aws/milestone` with body type raw → JSON. With the
pitch at 72:09 and one missing mark allowed:

| # | Body | Expect |
|---|---|---|
| 1 | `{"token": "TOKEN", "milestone": "started"}` | `200`. Within seconds, the subscriber has the "started" tag |
| 2 | `{"token": "TOKEN", "milestone": "progress", "minute": 10}` | `200`. Nothing changes in Kit |
| 3 | `{"token": "TOKEN", "milestone": "reached_pitch"}` | `200`. **Not qualified** (only one mark): the row shows `qualified` false; no tag, no count |
| 4 | `{"token": "TOKEN", "milestone": "cta_click"}` | `200`. They have the "clicked buy" tag |
| 5 | call 2 again with `minute` 20, 30, 40, 50 and 60, then call 3 | **Qualified** (only 70 missing): "watched" tag, and the watch count goes up by 1 |
| 6 | call 3 again | `200`. Another qualified row, but the watch count does **not** go up (once per run) |
| 7 | `{"token": "TOKEN", "milestone": "progress", "minute": 15}` | `400` |
| 8 | `{"token": "TOKEN", "milestone": "purchased"}` | `400` |
| 9 | `{"token": "TOKEN-WITH-ONE-LETTER-CHANGED", "milestone": "started"}` | `403` |

Then check the log: **DynamoDB** → **Explore items** → `evergreen_events`. The
`reached_pitch` rows show `qualified` and `missing_marks`, there's a `cta_click`
row, there are no rows for calls 7–9, and the `registered` row that started the
run has `pitch_counted_at`.

**Re-registering within the run.** Give the test subscriber the cart-window tag
by hand, submit the registration form, then repeat call 3: the watch count does
**not** go up (the registration was logged with `new_run` false).

**A new run.** Remove both window tags and submit the registration form again.
The new run has no progress marks yet, so call 3 is **not** qualified until you
repeat calls 2 and 5; then the watch count goes up by 1.

**No run.** Repeat call 3 with the token of a subscriber who has never used the
registration form: `200`, not qualified, no tag, no change to their watch
count, and a failure email saying they had no run on record.

**The buy button.** In a private window, open
`…on.aws/buy?indiv_token=TOKEN`:

| # | Address | Expect |
|---|---|---|
| 1 | with the test subscriber's token | the **checkout** page. A `cta_click` row and the "clicked buy" tag; within about 30 seconds Countdown Hero's contacts list for the cart timer has them, and Kit shows the cart-window tag and the cart deadline in the expiry field |
| 2 | the same again | checkout again; the same timer, not restarted (first trigger wins) |
| 3 | `TOKEN-WITH-ONE-LETTER-CHANGED` | the fallback page, with **no** token in its address; its button goes to the registration page. A `cta_click` row under `buy_button` with `token_status` `invalid` |
| 4 | with no `?indiv_token=` at all | as 3, with `token_status` `missing` |
| 5 | set `cart-trigger-endpoint` to the same address with the **whole** code at the end replaced by something made up, e.g. `…/xxxxxxxx` (changing one letter isn't enough: Countdown Hero seems to ignore some characters, found 20 Nov), and nudge the function so it reloads. Then repeat 1 | the fallback page **with** `indiv_token` in its address, and a failure email naming Countdown Hero. Put the setting back, nudge the function again, then click the page's button: checkout |

**The watch page token check.** POST to `…on.aws/watch-view`:

| # | Body | Expect |
|---|---|---|
| 1 | `{"token": "TOKEN"}` | `200`. A `watch_page_view` row under the subscriber |
| 2 | `{"token": "TOKEN-WITH-ONE-LETTER-CHANGED"}` | `403` with `"redirect"` set to `bad-link-url`. A row under `watch_page`, `token_status` `invalid`, and a failure email |
| 3 | `{}` | the same, with `token_status` `missing` |

**The end of the watch window.** In a private window, open
`…on.aws/watch-expired?indiv_token=TOKEN`:

| # | Address / setup | Expect |
|---|---|---|
| 1 | the test subscriber **without** the cart-window tag | the expired page. A `watch_expired_redirect` row, `outcome` `expired` |
| 2 | start their cart (the buy button, which makes Countdown Hero add the cart-window tag), then the same address | the replay copy, with the **cart** countdown. `outcome` `cart`. (Adding the tag by hand in Kit doesn't start the cart timer, so the copy would send them to the cart timer's not-in-countdown page) |
| 3 | `TOKEN-WITH-ONE-LETTER-CHANGED` | the expired page. A row under `watch_expired`, `token_status` `invalid` |
| 4 | with no `?indiv_token=` at all | the expired page. `token_status` `missing` |

**Page views.** POST to `…on.aws/page-view`:

| # | Body | Expect |
|---|---|---|
| 10 | `{"page": "registration", "utm_source": "test"}` | `200`. A `registration_page_view` row under `registration_page`, with `utm_source` |
| 11 | `{"page": "sales", "token": "TOKEN"}` | `200`. A `sales_page_visit` row under the subscriber, `token_status` `valid`. Nothing changes in Kit |
| 12 | `{"page": "sales"}` | `200`. A row under `sales_page`, `token_status` `missing` |
| 13 | `{"page": "sales", "token": "TOKEN-WITH-ONE-LETTER-CHANGED"}` | `200`. A row under `sales_page`, `token_status` `invalid` |
| 14 | `{"page": "watch"}` | `400` |

To test the real pages in a browser, see [`watch-page/README.md`](watch-page/README.md)
and [`page-views/README.md`](page-views/README.md).

**Website check.** Open any other website (e.g. `https://example.com`), open the
browser's developer console (View → Developer → JavaScript Console in Chrome)
and paste:

```js
fetch("https://YOUR-URL.lambda-url.REGION.on.aws/milestone", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({token: "TOKEN", milestone: "progress", minute: 20})}).then(r => console.log(r.status)).catch(e => console.log("Blocked:", e.message))
```

You should see **Blocked** (a CORS error), and no new row in the log.
Running the same line from a page on your allowed website should print `200`.
