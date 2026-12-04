"""
evergreen-sms-webinar-watch

Records how far each viewer gets through the evergreen SMS webinar.
New for the evergreen funnel (it does not replace the WordPress plugin's /kit/ and /kittag/ endpoints).

The watch page calls this function's Function URL at each milestone:

    POST /milestone
    {"token": "<indiv_token>", "milestone": "started"}
    {"token": "<indiv_token>", "milestone": "progress", "minute": 20}
    {"token": "<indiv_token>", "milestone": "reached_pitch"}
    {"token": "<indiv_token>", "milestone": "cta_click"}

What each milestone does is fixed here (milestone_actions below), using the tag
IDs and field name from Parameter Store. The page can't choose tags or fields,
so it can never apply sms-member or anything else.

  started        log it, then tag <started-tag-id>
  progress       log it (with the minute) - never calls Kit
  reached_pitch  log it, then decide whether they watched properly (below). If so,
                 tag <watched-tag-id> and add 1 to <watch-count-field>, once per run
  cta_click      log it, then tag <clicked-tag-id>. The watch page no longer sends
                 this (the buy button goes to GET /buy, below); it's still accepted
                 so an old copy of the page keeps working

Watched properly ("qualified"): the watch page only sends a progress mark when
the video actually plays across it, not when someone drags past it. When
reached_pitch arrives, the job counts the distinct progress minutes logged since
the start of the subscriber's current run (any device, any visit). The marks
required are every 10-minute mark at or before <pitch-second>; up to
<allowed-missing-marks> of them may be missing. The reached_pitch row is marked
qualified = true/false, with missing_marks listing any that were missing. Only
a qualified pitch is tagged and counted. Someone with no run on record can't
qualify: the pitch is logged as not qualified and admin is emailed.

The registration page and the sales page call the same Function URL once per
page load, to count visits. These only write to the event log; they never call Kit:

    POST /page-view
    {"page": "registration", "utm_source": "...", ...}
    {"page": "sales", "token": "<indiv_token>", "utm_source": "...", ...}

  registration  logs registration_page_view. Visitors haven't registered yet,
                so the row's subscriber_id is "registration_page"
  sales         logs sales_page_visit under the subscriber from the token, with
                token_status "valid". With no token, or one that doesn't check out,
                the row goes under "sales_page" with token_status "missing" or
                "invalid", so broken links still show up in the counts

Both pages may also send utm_source, utm_medium, utm_campaign and utm_content
(from their own address). Each is stored on the row if it's short, printable
text; anything else is left out. Every page load is counted: there's no visitor
ID or cookie, so the registration page conversion read from the log is a low
estimate (the GA4 figure is the high one).

The sales page's buy buttons go straight to the checkouts. Its page block reports
each click first, without holding the visitor up:

    POST /sales-click
    {"token": "<indiv_token>", "offer": "full"}     (offer: "full" or "6pay")

A good token logs cta_click under the subscriber with source "sales_page" and
the offer, then tags <clicked-tag-id> in the background, exactly as a watch page
click does. With no token, or one that doesn't check out, the click is logged
under subscriber_id "sales_page" with token_status "missing" or "invalid" (no Kit
call), so broken links still show up. Any other offer gets a 400 and nothing is
logged. Repeat clicks are each logged; reports count people.

The watch page's buy button is a plain link to the same Function URL:

    GET /buy?indiv_token=<indiv_token>

Countdown Hero keys its cart timer on the email, but the watch page only knows
the token, so this swaps one for the other:

  1. reads the subscriber from the token
  2. logs cta_click and tags <clicked-tag-id> in the background (as above)
  3. asks Kit for the subscriber's email (trying twice, briefly)
  4. POSTs {"subscriber": {"email_address": ...}} to <cart-trigger-endpoint>
     (trying twice, briefly). Countdown Hero starts the cart timer (or keeps one
     that's already running), which adds the cart-window tag and writes the deadline
  5. redirects the browser to <checkout-url>

If the token is missing or doesn't check out, the browser goes to
<buy-fallback-url> and the click is logged under subscriber_id "buy_button"
with token_status "missing" or "invalid". If Kit can't give the email or
Countdown Hero doesn't accept the trigger, the browser goes to
<buy-fallback-url> with indiv_token added (so that page's button can send them
back here to try again), the click is still logged, and admin is emailed. The
email is never logged or stored, and Countdown Hero's reply is never logged.

Both watch pages check the token as soon as they load, before showing the video:

    POST /watch-view
    {"token": "<indiv_token>"}

A good token logs watch_page_view under the subscriber and replies 200. A
missing or invalid one logs watch_page_view under subscriber_id "watch_page"
with token_status "missing" or "invalid", emails admin, and replies 403 with
{"redirect": <bad-link-url>}; the page then sends the browser there. Never
calls Kit.

The thank-you page asks for the new registrant's personal watch link, so its
"Start watching now" button can open the watch page straight away:

    POST /watch-link
    {"email": "<the email just registered>"}

The thank-you page only knows the email (the registration page keeps it in that
browser tab), and the link only works once the watch timer has started, a minute
or two after registering. So the page asks every few seconds, and this replies
{"ready": false} until all of these are true:

  1. Kit has an active subscriber with that email
  2. they have a 'registered' row in the event log from the last
     WATCH_LINK_MINUTES minutes, and evergreen-sms-webinar-registration has
     decided whether it started a new run (new_run is on the row)
  3. for a new run: <expires-field> holds a deadline at least
     NEW_RUN_MIN_HOURS hours after that registration, i.e. the watch timer for
     this run has started. (Someone re-registering during a run already has a
     running timer, so they're ready straight away.)
  4. their indiv_token field checks out as theirs

Then it replies {"ready": true, "link": ...}: <watch-link> with their email and
indiv_token, exactly like the link in their confirmation email, and logs
watch_link_given under the subscriber (source "thank_you_page").

The reply is the same {"ready": false} whether the email is unknown, Kit didn't
answer, or the timer just hasn't started yet, so the page can't be used to find
out who is on the list. The time limit in (2) means only someone who has just
registered gets a link this way. Countdown Hero writes the deadline in UK time
without saying so; (3) reads it as UTC, which is the same or an hour later, so
the check is safe all year round. The email is never logged or stored; the
subscriber ID found for it is kept in memory while the function stays warm, to
save Kit calls while the page asks again.

When the watch page's own Countdown Hero timer runs out, Countdown Hero sends
the browser to its expired page, which is set to:

    GET /watch-expired?indiv_token=<indiv_token>

(Countdown Hero passes on the watch page's query string, so the token arrives
with it. It also adds the email; that's ignored, because anyone can type an
email into an address but only a real token checks out.) The cart can outlast
the watch window, so someone whose cart is still open keeps the replay:

  1. reads the subscriber from the token
  2. asks Kit whether they have <in-cart-tag-id> (trying twice, briefly)
  3. with the tag: asks Kit for their email and redirects to <cart-watch-link>
     (the cart timer's page link for the second copy of the watch page), with
     {email} replaced and indiv_token added. Countdown Hero opens that copy
     with the cart countdown on it
  4. without it: redirects to <expired-url>

A missing or invalid token goes to <expired-url> (without a token there's no
telling who it is). If Kit can't answer, the browser goes to
<watch-expired-error-url> with indiv_token added, so that page's button can
send them back here to try again, and admin is emailed. Every visit logs one
watch_expired_redirect row with outcome "cart", "expired" or "error": under the
subscriber, or under subscriber_id "watch_expired" with token_status "missing"
or "invalid". The email is never logged or stored.

Every link to Countdown Hero in the evergreen emails goes through our own
website first, because Microsoft (Hotmail/Outlook) files an email in Junk when
its link points at Countdown Hero with the subscriber's email address in it.
The email links to a small redirect page on our website, e.g.

    https://www.example.com/go?to=watch&indiv_token=<indiv_token>&utm_source=...

and that page sends the browser on, with the same query string, to:

    GET /go?to=<watch|rewatch|sales>&indiv_token=<indiv_token>&utm_...=...

  1. reads the subscriber from the token
  2. asks Kit for the subscriber's email (trying twice, briefly)
  3. redirects to the matching Countdown Hero page link, with {email} replaced
     and indiv_token and the UTMs (utm_source, utm_medium, utm_campaign,
     utm_content) added. Countdown Hero passes them on to our page:
       watch    <watch-link>        the watch timer, for watch page A
       rewatch  <cart-watch-link>   the cart timer, for watch page B (the replay)
       sales    <sales-link>        the cart timer, for the sales page

It logs nothing in the event log. Link scanners (Microsoft's especially) open
links before the person does, so the visit is counted by the page it lands on,
not here. An unknown "to", or a missing or invalid token, goes to <bad-link-url>
(the registration page: re-registering resends a good link) and emails admin. If
Kit can't give the email, the browser goes to <go-error-url> with the same query
string, so that page's button can send them back here to try again, and admin is
emailed. The email is never logged or stored.

A "run" is one watch-and-purchase window. It starts with a registration made
while no window was open; evergreen-sms-webinar-registration marks that
'registered' row new_run = true. Re-registering while a window is open doesn't
start a new run.

The watch count means "how many runs they watched to the pitch", so it can
never exceed the registration count. Every reached_pitch is logged, re-watches
included, but the count only goes up once per run: the job finds the latest
'registered' row with new_run = true and marks it pitch_counted_at. DynamoDB
accepts only the first mark, so a re-watch during the cart window, a second tab
or a retried job can't count twice. If Kit then fails in a way worth retrying,
the mark is removed so the retry can count it.

How it works - the function runs in two modes:

1. PAGE MODE (the watch page calls the Function URL)
   Checks the token and where the call came from, writes the event to the
   DynamoDB event log, and replies straight away. Any Kit work is handed to a
   background run of this same function, so a slow or busy Kit never delays
   the page and can't lose a milestone.

2. JOB MODE (the background run)
   Qualifies a reached_pitch, applies the milestone's tags and, once per run,
   increments the watch count in Kit. If Kit is
   busy (429) or broken (5xx), or the network fails, the job raises an error and
   Lambda retries it automatically. If every retry fails, Lambda sends the failed
   job to the "on failure" SNS destination, which emails admin.

CORS is set on the Function URL itself, for the same website as allowed-origin.
This function also refuses any browser call whose Origin header is another site.

Nothing specific to one business is in this code. All of it is in Parameter Store,
and the function refuses to run if any of these is missing. Then every page call
replies 503, and admin is emailed at most once every 10 minutes (from each
running copy of the function), not once per call:

  Shared, SecureString, under PARAM_PREFIX (default /zki/):
    kit-api-key                 Kit v4 API key
    token-secret                secret used to make and read indiv_tokens

  This function's own, String, under PARAM_PREFIX + "evergreen-watch/":
    allowed-origin              the watch page's website, e.g. https://www.example.com
    started-tag-id              Kit tag ID for "started watching"
    watched-tag-id              Kit tag ID for "reached the pitch, having watched properly"
    clicked-tag-id              Kit tag ID for "clicked the buy button"
    watch-count-field           Kit custom field key for the lifetime watch count
    pitch-second                when the pitch starts, in seconds from the start of the
                                video. MUST match T_PITCH in the watch page script
    allowed-missing-marks       how many of the 10-minute marks before the pitch may be
                                missing and still count as watching properly, e.g. 1
    checkout-url                where the buy button sends people once the cart timer
                                has started: the evergreen offer's checkout
    cart-trigger-endpoint       the cart Countdown Hero's trigger address that accepts a
                                POST with the email as JSON (the trigger link without
                                the /email on the end)
    buy-fallback-url            where the buy button goes if it can't start the cart:
                                a page whose button sends them back to try again. No #
    in-cart-tag-id              Kit tag ID for "cart window open"
    cart-watch-link             the cart Countdown Hero's page link for the second copy of
                                the watch page, with {email} where the email goes
    expired-url                 the "this has expired" page
    watch-expired-error-url     where /watch-expired sends people if Kit can't answer: a page
                                whose button sends them back to try again
    bad-link-url                where a watch page with a missing or invalid token sends
                                people, e.g. the registration page
    watch-link                  the watch Countdown Hero's page link for the first copy of
                                the watch page, with {email} where the email goes
    expires-field               Kit custom field key that Countdown Hero writes the
                                deadline into ("yyyy-mm-dd HH:MM")
    sales-link                  the cart Countdown Hero's page link for the sales page,
                                with {email} where the email goes (for GET /go?to=sales)
    go-error-url                where GET /go sends people if Kit can't answer: a page
                                whose button sends them back to try again. No #

Lambda environment variables (all optional except FAILURE_TOPIC_ARN):
  FAILURE_TOPIC_ARN     SNS topic for failure emails
  PARAM_PREFIX          default /zki/
  EVENTS_TABLE          DynamoDB event log table, default evergreen_events
  MAX_PROGRESS_MINUTE   default 240 - progress minutes above this are refused

Contact jo@redkite.biz for more information!
"""

import base64
import json
import logging
import os
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from kit_token import read_token

logger = logging.getLogger()
logger.setLevel(logging.INFO)

PARAM_PREFIX = os.environ.get("PARAM_PREFIX", "/zki/")
FAILURE_TOPIC_ARN = os.environ.get("FAILURE_TOPIC_ARN")
EVENTS_TABLE = os.environ.get("EVENTS_TABLE", "evergreen_events")
MAX_PROGRESS_MINUTE = int(os.environ.get("MAX_PROGRESS_MINUTE", "240"))
PROGRESS_STEP = 10

KIT_API_BASE = "https://api.kit.com/v4/"
KIT_TIMEOUT_SECONDS = 10
BUY_KIT_TIMEOUT_SECONDS = 4   # someone is waiting on a click: keep each try short
BUY_KIT_ATTEMPTS = 2
CART_TRIGGER_TIMEOUT_SECONDS = 4   # someone is waiting on a click here too
CART_TRIGGER_ATTEMPTS = 2
KIT_TAGS_PER_PAGE = 1000   # Kit's maximum
KIT_TAG_PAGES = 5
MAX_EMAIL_LENGTH = 254
SSM_BATCH = 10   # AWS limit on names per GetParameters call
JOB_NAME = "kit_actions"
FAIL_EMAIL_SUBJECT = "Evergreen watch: failure"
MAX_BODY_BYTES = 2000

WATCH_LINK_MINUTES = 15   # how recent a registration must be to get a link on the thank-you page
NEW_RUN_MIN_HOURS = 95    # a new run's watch deadline is about 96 hours after registering
DEADLINE_FORMAT = "%Y-%m-%d %H:%M"   # how Countdown Hero writes the deadline into Kit
EVENT_AT_FORMAT = "%Y-%m-%dT%H:%M:%S"
MAX_CACHED_SUBSCRIBERS = 1000
SETTINGS_ALERT_EVERY_SECONDS = 600   # at most one "could not load settings" email per 10 minutes

MILESTONES = ("started", "progress", "reached_pitch", "cta_click")
SALES_OFFERS = ("full", "6pay")   # the offers the sales page's buy buttons can report

# page -> (event logged, source on the row; also the subscriber_id of anonymous rows)
PAGE_VIEWS = {
    "registration": ("registration_page_view", "registration_page"),
    "sales": ("sales_page_visit", "sales_page"),
}
UTM_FIELDS = ("utm_source", "utm_medium", "utm_campaign", "utm_content")
# GET /go?to=... -> the setting holding that Countdown Hero page link
GO_LINKS = {"watch": "watch_link", "rewatch": "cart_watch_link", "sales": "sales_link"}
MAX_UTM_LENGTH = 100

_clients = {}
_settings = None
_last_settings_alert = None   # when this copy of the function last emailed about its settings
_subscriber_ids = {}   # lower-case email -> Kit subscriber ID, for the thank-you page's repeat asks


class RetryableError(Exception):
    """Raised in job mode when trying again later might work. Lambda will retry."""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def lambda_handler(event, context):
    if "requestContext" in event:
        return handle_page_call(event, context)

    if event.get("job") == JOB_NAME:
        run_kit_actions(event.get("subscriber_id"), event.get("milestone"), event.get("event_at"))
        return {"ok": True}

    logger.error("Unrecognised event: %s", json.dumps(event)[:1000])
    return {"ok": False}


# ---------------------------------------------------------------------------
# Page mode
# ---------------------------------------------------------------------------

def handle_page_call(event, context):
    http = event["requestContext"].get("http", {})
    path = event.get("rawPath", "").rstrip("/")
    if path in ("/buy", "/watch-expired", "/go"):
        if http.get("method") != "GET":
            return respond(405, "GET only")
        if path == "/buy":
            return handle_buy(event, context)
        if path == "/go":
            return handle_go(event)
        return handle_watch_expired(event)
    if http.get("method") != "POST":
        return respond(405, "POST only")
    if path not in ("/milestone", "/page-view", "/watch-view", "/watch-link", "/sales-click"):
        return respond(404, "Not found")

    try:
        cfg = settings()
    except Exception as error:
        settings_failure(error)
        return respond(503, "Service temporarily unavailable")

    # Browsers always send Origin on a cross-site POST. Refuse other websites.
    origin = (event.get("headers") or {}).get("origin")
    if origin and origin.rstrip("/") != cfg["allowed_origin"].rstrip("/"):
        logger.warning("Refused call from origin %s", origin)
        return respond(403, "Forbidden")

    request = read_body(event)
    if request is None:
        return respond(400, "Bad request")

    if path == "/page-view":
        return record_page_view(request, cfg)
    if path == "/watch-view":
        return record_watch_view(request, cfg)
    if path == "/watch-link":
        return give_watch_link(request, cfg)
    if path == "/sales-click":
        return record_sales_click(request, cfg, context)
    return record_milestone(request, cfg, context)


def record_milestone(request, cfg, context):
    milestone = request.get("milestone")
    if milestone not in MILESTONES:
        return respond(400, "Unknown milestone")

    minute = None
    if milestone == "progress":
        minute = request.get("minute")
        if (not isinstance(minute, int) or isinstance(minute, bool) or minute <= 0
                or minute % PROGRESS_STEP or minute > MAX_PROGRESS_MINUTE):
            return respond(400, "Bad minute")

    subscriber_id = read_token(request.get("token"), cfg["token_secret"])
    if subscriber_id is None:
        logger.warning("Rejected invalid token for milestone %s", milestone)
        return respond(403, "Forbidden")

    try:
        event_at = log_event(subscriber_id, milestone, minute)
    except Exception as error:
        notify_failure(f"Could not write {milestone} event for subscriber {subscriber_id} "
                       f"to {EVENTS_TABLE}: {error}")
        return respond(503, "Service temporarily unavailable")

    actions = milestone_actions(milestone, cfg)
    if actions["tags"] or actions["increment"]:
        # The event is already logged; if this fails only the Kit update is missing
        if not start_kit_job(subscriber_id, milestone, event_at, context):
            return respond(503, "Service temporarily unavailable")

    logger.info("Recorded %s%s for subscriber %s", milestone,
                f" minute {minute}" if minute else "", subscriber_id)
    return respond(200, "OK")


def handle_buy(event, context):
    """The buy button: start the cart timer for this subscriber, then send the browser to checkout.

    A link click, not a script call, so there's no Origin check: anyone holding
    a token can only ever be sent to that subscriber's own cart.
    """
    try:
        cfg = settings()
    except Exception as error:
        settings_failure(error)
        return respond(503, "Service temporarily unavailable")

    token = (event.get("queryStringParameters") or {}).get("indiv_token") or ""
    subscriber_id = read_token(token, cfg["token_secret"]) if token else None
    if subscriber_id is None:
        status = "invalid" if token else "missing"
        logger.warning("Buy click with a %s token", status)
        try:
            log_event("buy_button", "cta_click", source="buy_button", details={"token_status": status})
        except Exception as error:
            notify_failure(f"Could not write a cta_click event (token {status}) to {EVENTS_TABLE}: {error}")
        return redirect(cfg["buy_fallback_url"])

    # Log and tag the click. Neither may stop the sale, so failures are only reported.
    event_at = None
    try:
        event_at = log_event(subscriber_id, "cta_click")
    except Exception as error:
        notify_failure(f"Could not write cta_click event for subscriber {subscriber_id} "
                       f"to {EVENTS_TABLE}: {error}")
    start_kit_job(subscriber_id, "cta_click", event_at, context)

    email, problem = subscriber_email(subscriber_id, cfg["kit_api_key"])
    if email is None:
        notify_failure(f"Buy button: could not get the email for subscriber {subscriber_id} from Kit "
                       f"({problem}), so they were sent to the fallback page instead of checkout")
        return redirect(with_token(cfg["buy_fallback_url"], token))

    problem = start_cart_timer(cfg["cart_trigger_endpoint"], email)
    if problem:
        notify_failure(f"Buy button: Countdown Hero did not start the cart timer for subscriber "
                       f"{subscriber_id} ({problem}), so they were sent to the fallback page instead of checkout")
        return redirect(with_token(cfg["buy_fallback_url"], token))

    logger.info("Started the cart for subscriber %s and sent them to checkout", subscriber_id)
    return redirect(cfg["checkout_url"])


def handle_watch_expired(event):
    """The watch timer has run out: back to the replay if their cart is open, otherwise the expired page.

    A link (Countdown Hero's expired redirect), so there's no Origin check.
    Someone holding a token can only ever reach that subscriber's own cart.
    """
    try:
        cfg = settings()
    except Exception as error:
        settings_failure(error)
        return respond(503, "Service temporarily unavailable")

    token = (event.get("queryStringParameters") or {}).get("indiv_token") or ""
    subscriber_id = read_token(token, cfg["token_secret"]) if token else None
    if subscriber_id is None:
        status = "invalid" if token else "missing"
        logger.warning("Watch window expiry with a %s token", status)
        log_watch_expired("watch_expired", "expired", {"token_status": status})
        return redirect(cfg["expired_url"])

    in_cart, problem = subscriber_has_tag(subscriber_id, cfg["in_cart_tag_id"], cfg["kit_api_key"])
    if in_cart is None:
        return watch_expired_error(subscriber_id, token, cfg, f"could not read their tags ({problem})")
    if not in_cart:
        log_watch_expired(subscriber_id, "expired")
        logger.info("Watch window over for subscriber %s, no cart: sent to the expired page", subscriber_id)
        return redirect(cfg["expired_url"])

    email, problem = subscriber_email(subscriber_id, cfg["kit_api_key"])
    if email is None:
        return watch_expired_error(subscriber_id, token, cfg, f"could not get their email ({problem})")
    log_watch_expired(subscriber_id, "cart")
    logger.info("Watch window over for subscriber %s, cart open: sent back to the replay", subscriber_id)
    return redirect(cart_link(cfg["cart_watch_link"], email, token))


def handle_go(event):
    """An email link, via our own redirect page: swap the token for the email and go on to Countdown Hero.

    A link, so there's no Origin check. Someone holding a token can only ever
    reach that subscriber's own Countdown Hero pages. Logs nothing in the event
    log (link scanners open these links too).
    """
    try:
        cfg = settings()
    except Exception as error:
        settings_failure(error)
        return respond(503, "Service temporarily unavailable")

    query = event.get("queryStringParameters") or {}
    to = query.get("to") or ""
    token = query.get("indiv_token") or ""
    if to not in GO_LINKS:
        notify_failure(f"Email link (/go) with an unknown destination {to[:30]!r}, so it went to the "
                       f"registration page. Check the email's link: to= must be watch, rewatch or sales")
        return redirect(cfg["bad_link_url"])
    subscriber_id = read_token(token, cfg["token_secret"]) if token else None
    if subscriber_id is None:
        status = "an invalid" if token else "no"
        notify_failure(f"Email link (/go?to={to}) with {status} indiv_token, so it went to the registration "
                       f"page. Check the email's link has ?indiv_token={{{{subscriber.indiv_token}}}}")
        return redirect(cfg["bad_link_url"])

    utms = utm_values(query)
    email, problem = subscriber_email(subscriber_id, cfg["kit_api_key"])
    if email is None:
        notify_failure(f"Email link (/go?to={to}): could not get the email for subscriber {subscriber_id} "
                       f"from Kit ({problem}), so they were sent to the try-again page")
        error_url = cfg["go_error_url"]
        return redirect(error_url + ("&" if "?" in error_url else "?")
                        + urlencode({"to": to, "indiv_token": token, **utms}))

    link = cart_link(cfg[GO_LINKS[to]], email, token)
    if utms:
        link += "&" + urlencode(utms)
    logger.info("Email link: sent subscriber %s on to the %s link", subscriber_id, to)
    return redirect(link)


def watch_expired_error(subscriber_id, token, cfg, what):
    notify_failure(f"Watch window expiry: {what} for subscriber {subscriber_id} from Kit, so they were sent "
                   f"to the try-again page instead of the replay or the expired page")
    log_watch_expired(subscriber_id, "error")
    return redirect(with_token(cfg["watch_expired_error_url"], token))


def log_watch_expired(subscriber_id, outcome, details=None):
    """Log one watch_expired_redirect row. A failure is reported but never stops the redirect."""
    try:
        log_event(subscriber_id, "watch_expired_redirect", source="watch_expired",
                  details={"outcome": outcome, **(details or {})})
    except Exception as error:
        notify_failure(f"Could not write a watch_expired_redirect event ({outcome}) for {subscriber_id} "
                       f"to {EVENTS_TABLE}: {error}")


def start_kit_job(subscriber_id, milestone, event_at, context):
    """Hand the Kit work to a background run. Returns False (and emails admin) if it couldn't start."""
    try:
        lambda_client().invoke(
            FunctionName=context.invoked_function_arn,
            InvocationType="Event",
            Payload=json.dumps({"job": JOB_NAME, "subscriber_id": subscriber_id,
                                "milestone": milestone, "event_at": event_at}).encode("utf-8"),
        )
        return True
    except Exception as error:
        notify_failure(f"Logged {milestone} for subscriber {subscriber_id} but could not start "
                       f"the Kit update: {error}")
        return False


def quick_kit_get(endpoint, api_key):
    """GET from Kit while someone waits: two short tries. Returns (body, None) or (None, problem)."""
    problem = "no reply"
    for _ in range(BUY_KIT_ATTEMPTS):
        try:
            status, body = kit_request("GET", endpoint, None, api_key, timeout=BUY_KIT_TIMEOUT_SECONDS)
        except RetryableError:
            problem = "a network error"
            continue
        if status == 429 or status >= 500:
            problem = f"status {status}"
            continue
        if not 200 <= status < 300:
            return None, f"status {status}"
        return body, None
    return None, problem


def subscriber_email(subscriber_id, api_key):
    """(email, None), or (None, problem). Never logs the email or Kit's reply."""
    body, problem = quick_kit_get(f"subscribers/{subscriber_id}", api_key)
    if body is None:
        return None, problem
    try:
        email = json.loads(body)["subscriber"]["email_address"]
    except (ValueError, KeyError, TypeError):
        email = None
    if usable_email(email):
        return email, None
    return None, "a reply with no usable email"


def subscriber_has_tag(subscriber_id, tag_id, api_key):
    """(True or False, None), or (None, problem) if Kit couldn't say."""
    query = {"per_page": KIT_TAGS_PER_PAGE}
    for _ in range(KIT_TAG_PAGES):
        body, problem = quick_kit_get(f"subscribers/{subscriber_id}/tags?{urlencode(query)}", api_key)
        if body is None:
            return None, problem
        try:
            reply = json.loads(body)
            ids = {str(tag["id"]) for tag in reply["tags"]}
            pagination = reply.get("pagination") or {}
        except (ValueError, KeyError, TypeError, AttributeError):
            return None, "a reply with no tag list"
        if tag_id in ids:
            return True, None
        if not pagination.get("has_next_page") or not pagination.get("end_cursor"):
            return False, None
        query["after"] = pagination["end_cursor"]
    return None, f"more than {KIT_TAG_PAGES * KIT_TAGS_PER_PAGE} tags"


def usable_email(email):
    return (isinstance(email, str) and 3 <= len(email) <= MAX_EMAIL_LENGTH and "@" in email
            and email.isprintable() and not any(c.isspace() for c in email))


def start_cart_timer(endpoint, email):
    """POST the email to Countdown Hero's trigger address, two short tries. None on success, else the problem.

    Starting a timer that's already running keeps it, so trying again is safe.
    Never logs the email or Countdown Hero's reply.
    """
    data = json.dumps({"subscriber": {"email_address": email}}).encode("utf-8")
    problem = "no reply"
    for _ in range(CART_TRIGGER_ATTEMPTS):
        request = urllib.request.Request(endpoint, data=data, method="POST",
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=CART_TRIGGER_TIMEOUT_SECONDS) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        except (urllib.error.URLError, TimeoutError, OSError):
            problem = "a network error"
            continue
        if 200 <= status < 300:
            return None
        problem = f"status {status}"
        if status != 429 and status < 500:
            return problem  # refused: trying again won't help
    return problem


def cart_link(template, email, token):
    """A Countdown Hero link for this subscriber, with the token passed on to the Kajabi page."""
    return with_token(template.replace("{email}", quote(email, safe="@+")), token)


def with_token(link, token):
    return link + ("&" if "?" in link else "?") + urlencode({"indiv_token": token})


def redirect(location):
    return {
        "statusCode": 302,
        "headers": {"Location": location, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        "body": "",
    }


def record_page_view(request, cfg):
    """Log one load of the registration or sales page. Never calls Kit."""
    page = request.get("page")
    if not isinstance(page, str) or page not in PAGE_VIEWS:
        return respond(400, "Unknown page")
    event_type, source = PAGE_VIEWS[page]

    details = utm_values(request)
    subscriber_id = source  # anonymous unless a good token says who it is
    if page == "sales":
        token = request.get("token")
        if token is None or token == "":
            details["token_status"] = "missing"
        else:
            found = read_token(token, cfg["token_secret"])
            if found is None:
                logger.warning("Sales page visit with an invalid token")
                details["token_status"] = "invalid"
            else:
                subscriber_id = found
                details["token_status"] = "valid"

    try:
        log_event(subscriber_id, event_type, source=source, details=details)
    except Exception as error:
        notify_failure(f"Could not write {event_type} event for {subscriber_id} to {EVENTS_TABLE}: {error}")
        return respond(503, "Service temporarily unavailable")

    logger.info("Recorded %s for %s", event_type, subscriber_id)
    return respond(200, "OK")


def record_sales_click(request, cfg, context):
    """A buy button on the sales page was clicked. Log it like a watch page click, with the offer."""
    offer = request.get("offer")
    if not isinstance(offer, str) or offer not in SALES_OFFERS:
        return respond(400, "Unknown offer")

    details = {"offer": offer}
    subscriber_id = "sales_page"  # anonymous unless a good token says who it is
    token = request.get("token")
    if token is None or token == "":
        details["token_status"] = "missing"
    else:
        found = read_token(token, cfg["token_secret"])
        if found is None:
            logger.warning("Sales page buy click with an invalid token")
            details["token_status"] = "invalid"
        else:
            subscriber_id = found

    try:
        event_at = log_event(subscriber_id, "cta_click", source="sales_page", details=details)
    except Exception as error:
        notify_failure(f"Could not write a sales page cta_click event for {subscriber_id} "
                       f"to {EVENTS_TABLE}: {error}")
        return respond(503, "Service temporarily unavailable")

    if "token_status" not in details:
        # The click is already logged; if this fails only the Kit tag is missing
        if not start_kit_job(subscriber_id, "cta_click", event_at, context):
            return respond(503, "Service temporarily unavailable")

    logger.info("Recorded sales page cta_click (%s) for %s", offer, subscriber_id)
    return respond(200, "OK")


def record_watch_view(request, cfg):
    """A watch page has loaded: check its token before it shows the video. Never calls Kit."""
    token = request.get("token")
    subscriber_id = read_token(token, cfg["token_secret"]) if isinstance(token, str) and token else None
    if subscriber_id is None:
        status = "invalid" if token else "missing"
        logger.warning("Watch page opened with %s token", "an invalid" if token else "a missing")
        try:
            log_event("watch_page", "watch_page_view", details={"token_status": status})
        except Exception as error:
            notify_failure(f"Could not write a watch_page_view event (token {status}) to {EVENTS_TABLE}: {error}")
        notify_failure(f"A watch page was opened with a {status} indiv_token, so the visitor was sent to "
                       f"bad-link-url instead of seeing the video")
        return respond(403, "Forbidden", redirect=cfg["bad_link_url"])

    try:
        log_event(subscriber_id, "watch_page_view")
    except Exception as error:
        # Only the log is missing: never stop someone watching for this
        notify_failure(f"Could not write watch_page_view event for subscriber {subscriber_id} "
                       f"to {EVENTS_TABLE}: {error}")
    logger.info("Recorded watch_page_view for subscriber %s", subscriber_id)
    return respond(200, "OK")


def give_watch_link(request, cfg):
    """The thank-you page's button: the new registrant's personal watch link, once their watch timer has started."""
    email = request.get("email")
    if not isinstance(email, str) or not usable_email(email.strip()):
        return respond(400, "Bad email")
    email = email.strip()

    subscriber_id = find_subscriber_id(email, cfg["kit_api_key"])
    if subscriber_id is None:
        return not_ready()

    registration = recent_registration(subscriber_id)
    if registration is None or "new_run" not in registration:
        return not_ready()

    body, problem = quick_kit_get(f"subscribers/{subscriber_id}", cfg["kit_api_key"])
    if body is None:
        logger.warning("Watch link: could not read subscriber %s from Kit (%s)", subscriber_id, problem)
        return not_ready()
    try:
        subscriber = json.loads(body)["subscriber"]
        kit_email = subscriber["email_address"]
        fields = subscriber.get("fields") or {}
    except (ValueError, KeyError, TypeError, AttributeError):
        logger.warning("Watch link: unexpected Kit reply for subscriber %s", subscriber_id)
        return not_ready()

    if registration["new_run"] and not timer_started_for(registration["event_at"], fields.get(cfg["expires_field"])):
        return not_ready()

    token = fields.get("indiv_token")
    if not isinstance(token, str) or read_token(token, cfg["token_secret"]) != subscriber_id or not usable_email(kit_email):
        # Ready apart from this, so it won't fix itself: tell admin
        notify_failure(f"Watch link: subscriber {subscriber_id} registered but has no usable indiv_token or email "
                       f"in Kit, so the thank-you page couldn't give them a watch link")
        return not_ready()

    try:
        log_event(subscriber_id, "watch_link_given", source="thank_you_page")
    except Exception as error:
        # Only the log is missing: never stop someone watching for this
        notify_failure(f"Could not write watch_link_given event for subscriber {subscriber_id} "
                       f"to {EVENTS_TABLE}: {error}")
    logger.info("Gave subscriber %s their watch link on the thank-you page", subscriber_id)
    return respond(200, "OK", ready=True, link=cart_link(cfg["watch_link"], kit_email, token))


def not_ready():
    return respond(200, "Not ready", ready=False)


def find_subscriber_id(email, api_key):
    """The active Kit subscriber with this email, or None (not found, or Kit couldn't say)."""
    key = email.lower()
    if key in _subscriber_ids:
        return _subscriber_ids[key]
    body, problem = quick_kit_get(f"subscribers?{urlencode({'email_address': email})}", api_key)
    if body is None:
        logger.warning("Watch link: Kit subscriber search failed (%s)", problem)
        return None
    try:
        matches = [str(s["id"]) for s in json.loads(body)["subscribers"]
                   if str(s.get("email_address", "")).lower() == key]
    except (ValueError, KeyError, TypeError, AttributeError):
        logger.warning("Watch link: unexpected reply to the Kit subscriber search")
        return None
    if len(matches) != 1 or not matches[0].isdigit():
        return None
    if len(_subscriber_ids) >= MAX_CACHED_SUBSCRIBERS:
        _subscriber_ids.clear()
    _subscriber_ids[key] = matches[0]
    return matches[0]


def recent_registration(subscriber_id):
    """The newest 'registered' row from the last WATCH_LINK_MINUTES minutes, as a dict, or None."""
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=WATCH_LINK_MINUTES)).strftime(EVENT_AT_FORMAT)
    query = {
        "KeyConditionExpression": Key("subscriber_id").eq(subscriber_id) & Key("event_at").gte(cutoff),
        "FilterExpression": Attr("event").eq("registered"),
        "ProjectionExpression": "event_at, new_run",
        "ScanIndexForward": False,  # newest first
    }
    try:
        while True:
            page = events_table().query(**query)
            if page.get("Items"):
                return page["Items"][0]
            if "LastEvaluatedKey" not in page:
                return None
            query["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    except Exception as error:
        logger.warning("Watch link: could not read the event log for subscriber %s: %s", subscriber_id, error)
        return None


def timer_started_for(registration_event_at, deadline):
    """True if the deadline in Kit belongs to the run this registration started (not an earlier one)."""
    try:
        registered = datetime.strptime(registration_event_at[:19], EVENT_AT_FORMAT)
        # UK time read as UTC: the same or an hour later than the real moment, so never too early
        written = datetime.strptime(str(deadline).strip(), DEADLINE_FORMAT)
    except (TypeError, ValueError):
        return False
    return written >= registered + timedelta(hours=NEW_RUN_MIN_HOURS)


def utm_values(request):
    """The UTM values sent with a page view, trimmed. Anything that isn't short, printable text is left out."""
    values = {}
    for name in UTM_FIELDS:
        value = request.get(name)
        if isinstance(value, str):
            value = value.strip()
            if value and len(value) <= MAX_UTM_LENGTH and value.isprintable():
                values[name] = value
    return values


def read_body(event):
    """Return the request body as a dict, or None if it isn't a small JSON object."""
    body = event.get("body") or ""
    try:
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8")
        if len(body) > MAX_BODY_BYTES:
            return None
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def log_event(subscriber_id, event_type, minute=None, source="watch_page", details=None):
    """Write one row to the event log. Returns its event_at (the row's sort key)."""
    now = datetime.now(timezone.utc)
    item = {
        "subscriber_id": subscriber_id,
        # Timestamp first so rows sort by time; the random suffix keeps two
        # events in the same millisecond from overwriting each other
        "event_at": now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z#{secrets.token_hex(3)}",
        "event": event_type,
        "source": source,
    }
    if minute is not None:
        item["minute"] = minute
    for name, value in (details or {}).items():
        item.setdefault(name, value)  # can't overwrite the key or event fields
    events_table().put_item(Item=item)
    return item["event_at"]


def respond(status_code, message, **extra):
    # No CORS headers here: the Function URL adds them. Adding them twice breaks browsers.
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"response": message, **extra}),
    }


# ---------------------------------------------------------------------------
# Job mode
# ---------------------------------------------------------------------------

def milestone_actions(milestone, cfg):
    """What each milestone is allowed to do. This is the allow-list: nothing else can be tagged or incremented."""
    return {
        "started": {"tags": [cfg["started_tag_id"]], "increment": None, "qualify": False},
        "progress": {"tags": [], "increment": None, "qualify": False},
        "reached_pitch": {"tags": [cfg["watched_tag_id"]], "increment": cfg["watch_count_field"], "qualify": True},
        "cta_click": {"tags": [cfg["clicked_tag_id"]], "increment": None, "qualify": False},
    }[milestone]


def run_kit_actions(subscriber_id, milestone, event_at=None):
    if milestone not in MILESTONES or not str(subscriber_id or "").isdigit():
        notify_failure(f"Background job received bad input: subscriber {subscriber_id!r}, milestone {milestone!r}")
        return

    cfg = settings()  # an exception here makes Lambda retry
    actions = milestone_actions(milestone, cfg)

    if actions["qualify"]:
        if not isinstance(event_at, str) or not event_at:
            notify_failure(f"Background job for {milestone} (subscriber {subscriber_id}) had no event_at")
            return
        if not pitch_qualifies(subscriber_id, event_at, cfg):
            return  # logged as not qualified: no tag, no count

    for tag_id in actions["tags"]:
        tag_subscriber(subscriber_id, tag_id, cfg["kit_api_key"])

    # Count last, so a retry caused by a tag failure can't count twice
    if actions["increment"]:
        count_once_per_run(subscriber_id, actions["increment"], cfg["kit_api_key"])


def required_marks(pitch_second):
    """The 10-minute marks at or before the pitch, e.g. pitch at 4329 s -> [10, 20, ..., 70]."""
    return [m for m in range(PROGRESS_STEP, MAX_PROGRESS_MINUTE + 1, PROGRESS_STEP) if m * 60 <= pitch_second]


def pitch_qualifies(subscriber_id, event_at, cfg):
    """
    Decide whether this reached_pitch counts as watching properly, and record the
    decision on its row. True if they played through enough 10-minute marks in their current run.
    """
    run_start = latest_run_start(subscriber_id)  # a DynamoDB error here makes Lambda retry
    if run_start is None:
        record_qualified(subscriber_id, event_at, False, None)
        notify_failure(f"Subscriber {subscriber_id} reached the pitch with no run on record (no registration "
                       f"that started a watch-and-purchase window). Logged as not qualified: not tagged, not counted.")
        return False

    played = progress_minutes_since(subscriber_id, run_start)
    missing = [m for m in required_marks(int(cfg["pitch_second"])) if m not in played]
    qualified = len(missing) <= int(cfg["allowed_missing_marks"])
    record_qualified(subscriber_id, event_at, qualified, missing)
    logger.info("Pitch for subscriber %s %s (missing marks: %s)", subscriber_id,
                "qualified" if qualified else "not qualified", missing or "none")
    return qualified


def progress_minutes_since(subscriber_id, since_event_at):
    """The distinct progress minutes logged for this subscriber at or after since_event_at."""
    query = {
        "KeyConditionExpression": Key("subscriber_id").eq(subscriber_id) & Key("event_at").gte(since_event_at),
        "FilterExpression": Attr("event").eq("progress"),
        "ProjectionExpression": "#m",
        "ExpressionAttributeNames": {"#m": "minute"},
    }
    minutes = set()
    while True:
        page = events_table().query(**query)
        minutes.update(int(item["minute"]) for item in page.get("Items", []) if "minute" in item)
        if "LastEvaluatedKey" not in page:
            return minutes
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def record_qualified(subscriber_id, event_at, qualified, missing):
    """Record on the reached_pitch row whether it counted, and which marks were missing."""
    values = {":q": qualified}
    expression = "SET qualified = :q"
    if missing is not None:
        expression += ", missing_marks = :mm"
        values[":mm"] = missing
    events_table().update_item(
        Key={"subscriber_id": subscriber_id, "event_at": event_at},
        UpdateExpression=expression,
        ConditionExpression="attribute_exists(event_at)",
        ExpressionAttributeValues=values,
    )


def count_once_per_run(subscriber_id, field, api_key):
    """Add 1 to the watch count, unless this subscriber's current run has already been counted."""
    registration = latest_run_start(subscriber_id)  # a DynamoDB error here makes Lambda retry
    if registration is None:
        notify_failure(f"Subscriber {subscriber_id} has no run on record, so {field} was not increased.")
        return
    if not mark_pitch_counted(subscriber_id, registration):
        logger.info("Run starting %s for subscriber %s already counted for %s", registration, subscriber_id, field)
        return
    try:
        increment_field(subscriber_id, field, api_key)
    except RetryableError:
        unmark_pitch_counted(subscriber_id, registration)  # let the retry count it
        raise


def latest_run_start(subscriber_id):
    """Return the event_at of the 'registered' row that started the subscriber's latest run, or None."""
    query = {
        "KeyConditionExpression": Key("subscriber_id").eq(subscriber_id),
        "FilterExpression": Attr("event").eq("registered") & Attr("new_run").eq(True),
        "ProjectionExpression": "event_at",
        "ScanIndexForward": False,  # newest first
    }
    while True:
        page = events_table().query(**query)
        if page.get("Items"):
            return page["Items"][0]["event_at"]
        if "LastEvaluatedKey" not in page:
            return None
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def mark_pitch_counted(subscriber_id, registration_event_at):
    """Mark the registration as counted. True if this call made the mark, False if it was already there."""
    try:
        events_table().update_item(
            Key={"subscriber_id": subscriber_id, "event_at": registration_event_at},
            UpdateExpression="SET pitch_counted_at = :now",
            ConditionExpression="attribute_exists(event_at) AND attribute_not_exists(pitch_counted_at)",
            ExpressionAttributeValues={":now": datetime.now(timezone.utc).isoformat()},
        )
        return True
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise


def unmark_pitch_counted(subscriber_id, registration_event_at):
    try:
        events_table().update_item(
            Key={"subscriber_id": subscriber_id, "event_at": registration_event_at},
            UpdateExpression="REMOVE pitch_counted_at",
        )
    except Exception as error:
        notify_failure(f"Could not unmark registration {registration_event_at} for subscriber {subscriber_id} "
                       f"after a Kit failure; their watch count may be 1 short: {error}")


def tag_subscriber(subscriber_id, tag_id, api_key):
    status, body = kit_request("POST", f"tags/{tag_id}/subscribers/{subscriber_id}", {}, api_key)
    if check_kit_status(status, body, f"tagging subscriber {subscriber_id} with {tag_id}"):
        logger.info("Tagged subscriber %s with %s", subscriber_id, tag_id)


def increment_field(subscriber_id, field, api_key):
    status, body = kit_request("GET", f"subscribers/{subscriber_id}", None, api_key)
    if not check_kit_status(status, body, f"reading subscriber {subscriber_id}"):
        return
    try:
        current = json.loads(body)["subscriber"]["fields"].get(field)
    except (ValueError, KeyError, TypeError, AttributeError):
        notify_failure(f"Unexpected reply reading subscriber {subscriber_id}: {body[:300]}")
        return

    new_value = str(as_count(current) + 1)
    status, body = kit_request("PUT", f"subscribers/{subscriber_id}", {"fields": {field: new_value}}, api_key)
    if not check_kit_status(status, body, f"setting {field} for subscriber {subscriber_id}"):
        return
    try:
        saved = json.loads(body)["subscriber"]["fields"].get(field)
    except (ValueError, KeyError, TypeError, AttributeError):
        saved = None
    if str(saved) != new_value:
        notify_failure(f"Kit accepted {field} = {new_value} for subscriber {subscriber_id} "
                       f"but its record shows {saved!r}")
        return
    logger.info("Set %s to %s for subscriber %s", field, new_value, subscriber_id)


def as_count(value):
    """Blank or non-numeric counts as 0."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return max(number, 0)


def check_kit_status(status, body, what):
    """True on success. Raises RetryableError if a retry might help; emails admin otherwise."""
    if 200 <= status < 300:
        return True
    if status == 429 or status >= 500:
        raise RetryableError(f"Kit returned {status} {what}: {body[:300]}")
    notify_failure(f"Kit returned {status} {what}: {body[:1000]}")
    return False


def kit_request(method, endpoint, body, api_key, timeout=KIT_TIMEOUT_SECONDS):
    """Call the Kit v4 API. Returns (status_code, response_text). Raises RetryableError on network failure."""
    request = urllib.request.Request(
        KIT_API_BASE + endpoint,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Kit-Api-Key": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RetryableError(f"Network error calling Kit {endpoint}: {error}") from error


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def settings():
    """Load secrets from Parameter Store once per container, then reuse them."""
    global _settings
    if _settings is None:
        own = PARAM_PREFIX + "evergreen-watch/"
        names = {
            "kit_api_key": PARAM_PREFIX + "kit-api-key",
            "token_secret": PARAM_PREFIX + "token-secret",
            "allowed_origin": own + "allowed-origin",
            "started_tag_id": own + "started-tag-id",
            "watched_tag_id": own + "watched-tag-id",
            "clicked_tag_id": own + "clicked-tag-id",
            "watch_count_field": own + "watch-count-field",
            "pitch_second": own + "pitch-second",
            "allowed_missing_marks": own + "allowed-missing-marks",
            "checkout_url": own + "checkout-url",
            "cart_trigger_endpoint": own + "cart-trigger-endpoint",
            "buy_fallback_url": own + "buy-fallback-url",
            "in_cart_tag_id": own + "in-cart-tag-id",
            "cart_watch_link": own + "cart-watch-link",
            "expired_url": own + "expired-url",
            "watch_expired_error_url": own + "watch-expired-error-url",
            "bad_link_url": own + "bad-link-url",
            "watch_link": own + "watch-link",
            "expires_field": own + "expires-field",
            "sales_link": own + "sales-link",
            "go_error_url": own + "go-error-url",
        }
        # GetParameters takes at most SSM_BATCH names per call
        wanted = list(names.values())
        found = {}
        for start in range(0, len(wanted), SSM_BATCH):
            response = ssm_client().get_parameters(Names=wanted[start:start + SSM_BATCH], WithDecryption=True)
            found.update({p["Name"]: p["Value"] for p in response["Parameters"]})
        missing = [name for name in names.values() if not found.get(name)]
        if missing:
            raise RuntimeError(f"Missing or empty parameters: {', '.join(missing)}")
        loaded = {key: found[name].strip() for key, name in names.items()}
        for key in ("started_tag_id", "watched_tag_id", "clicked_tag_id", "in_cart_tag_id"):
            if not loaded[key].isdigit():
                raise RuntimeError(f"{names[key]} must be a Kit tag ID (digits only), got {loaded[key]!r}")
        if not loaded["pitch_second"].isdigit() or not 0 < int(loaded["pitch_second"]) <= MAX_PROGRESS_MINUTE * 60:
            raise RuntimeError(f"{names['pitch_second']} must be a whole number of seconds, "
                               f"at most {MAX_PROGRESS_MINUTE * 60}, got {loaded['pitch_second']!r}")
        if not loaded["allowed_missing_marks"].isdigit():
            raise RuntimeError(f"{names['allowed_missing_marks']} must be a whole number (0 or more), "
                               f"got {loaded['allowed_missing_marks']!r}")
        for key in ("allowed_origin", "checkout_url", "cart_trigger_endpoint", "buy_fallback_url",
                    "cart_watch_link", "expired_url", "watch_expired_error_url", "bad_link_url", "watch_link",
                    "sales_link", "go_error_url"):
            if not loaded[key].startswith("https://"):
                raise RuntimeError(f"{names[key]} must start with https://, got {loaded[key]!r}")
        for key in ("cart_watch_link", "watch_link", "sales_link"):
            if loaded[key].count("{email}") != 1 or "#" in loaded[key]:
                raise RuntimeError(f"{names[key]} must contain {{email}} exactly once (where the "
                                   f"email goes) and no #, got {loaded[key]!r}")
        if loaded["watch_link"] == loaded["cart_watch_link"]:
            raise RuntimeError(f"{names['watch_link']} must be the WATCH timer's page link, "
                               f"not the cart timer's ({names['cart_watch_link']})")
        if loaded["sales_link"] in (loaded["watch_link"], loaded["cart_watch_link"]):
            raise RuntimeError(f"{names['sales_link']} must be the cart timer's page link for the SALES page, "
                               f"not the same as {names['watch_link']} or {names['cart_watch_link']}")
        if not all(c.isalnum() or c == "_" for c in loaded["expires_field"]):
            raise RuntimeError(f"{names['expires_field']} must be a Kit custom field key (letters, digits "
                               f"and _), got {loaded['expires_field']!r}")
        if "{email}" in loaded["cart_trigger_endpoint"]:
            raise RuntimeError(f"{names['cart_trigger_endpoint']} is the trigger address WITHOUT the email "
                               f"(it's sent in the body), got {loaded['cart_trigger_endpoint']!r}")
        for key in ("watch_expired_error_url", "buy_fallback_url", "go_error_url"):
            if "#" in loaded[key]:
                raise RuntimeError(f"{names[key]} must not contain # (the token is added to it), "
                                   f"got {loaded[key]!r}")
        _settings = loaded
    return _settings


def _client(name):
    if name not in _clients:
        _clients[name] = boto3.client(name)
    return _clients[name]


def ssm_client():
    return _client("ssm")


def lambda_client():
    return _client("lambda")


def sns_client():
    return _client("sns")


def events_table():
    if "table" not in _clients:
        _clients["table"] = boto3.resource("dynamodb").Table(EVENTS_TABLE)
    return _clients["table"]


def settings_failure(error):
    """Settings couldn't be loaded. Every page call fails the same way until they're fixed,
    so email admin at most once every SETTINGS_ALERT_EVERY_SECONDS (per running copy of the function)."""
    global _last_settings_alert
    message = f"Could not load settings from Parameter Store: {error}"
    now = time.monotonic()
    if _last_settings_alert is not None and now - _last_settings_alert < SETTINGS_ALERT_EVERY_SECONDS:
        logger.error(message)
        return
    _last_settings_alert = now
    notify_failure(message + f"\n\n(Until it's fixed, every call to this function fails. You'll get this email "
                             f"at most once every {SETTINGS_ALERT_EVERY_SECONDS // 60} minutes from each running "
                             f"copy of the function.)")


def notify_failure(message):
    """Log the problem and email it to admin via SNS. Never raises."""
    logger.error(message)
    if not FAILURE_TOPIC_ARN:
        logger.error("FAILURE_TOPIC_ARN not set, so no email was sent")
        return
    try:
        sns_client().publish(TopicArn=FAILURE_TOPIC_ARN, Subject=FAIL_EMAIL_SUBJECT, Message=message[:5000])
    except Exception as error:
        logger.error("Failed to publish SNS notification: %s", error)
