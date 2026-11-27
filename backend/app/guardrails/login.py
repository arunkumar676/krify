"""Pages that need a sign-in, and the user's saved logins.

The password never goes through the AI. Two ways to get past a sign-in, both without it:
  - the `saved_login` tool: the user saved a login in the extension (extension/tools/logins.js); the extension types
    it into the page itself. This server only ever learns WHICH SITES have a saved login (the side panel sends
    the list with each task: Agent.saved_logins) – never a username or a password.
  - ask_user(login=true): the user signs in on the page themselves and presses "I've signed in – continue".
Nothing here may ask the user for a password in the chat, or let one through: what is typed in the chat goes to
an AI provider and into the task history.
"""

import re
from urllib.parse import urlsplit

MAX_TRIES = 2  # `saved_login` calls per site in one task: a third means the saved login is wrong or needs a code / captcha

# --- the AI is sent back (once each) ---
WALL_REJECTED = (
    "REJECTED – not sent to the user: the page says its content needs a sign-in ({wall}), so \"nothing found\" would "
    "not be true – the data is behind the login. {how}"
)
WALL_HOW_SAVED = ("Krify has a saved login for this site: if there's no sign-in form yet click the site's Login "
                  "link/button, then call saved_login (you never see the username or password).")
WALL_HOW_ASK = ("Ask the user to sign in themselves: ask_user with login=true, saying what to do (\"This data is for "
                "members. Please sign in on this page, then press Continue.\"). Never ask for the password in the chat.")
PASSWORD_REJECTED = (
    "REJECTED – not sent to the user: never ask the user to type a password (or passcode) into the chat – it would go "
    "to an AI provider and the saved history. {how}"
)
HOW_SAVED = "Krify has a saved login for this site: call saved_login."
HOW_ASK = ("Ask with login=true instead (\"Please sign in on this page, then press Continue\"): they type it into "
           "the page themselves.")
GIVE_UP = ("NOT done: saved_login was already tried {n} times for {site} and the page still asks for a sign-in – the saved "
           "login may be wrong, or the site wants a code or captcha. Don't try again: ask_user with login=true so the "
           "user signs in themselves.")
AFTER_LOGIN = (" Look at the page: if it still shows the sign-in form or an error, the saved login may be wrong or the "
               "site wants a code/captcha – then ask_user with login=true. Don't call saved_login again unless the page "
               "moved on to the next sign-in step.")

SIGN_IN_WORDS = re.compile(r"\b(log ?in|sign ?in|login|signed|logged)\b", re.I)
# Asking the user to GIVE a password ("what is your password?", "please enter your password") – not "type it into the
# page yourself", which is the login handoff.
ASKS_PASSWORD = re.compile(r"\b(what('s| is)|tell me|give me|provide|share|send|enter|type|need)\b[^.?!]{0,40}"
                           r"\b(password|passcode|passwd)\b", re.I)
ABOUT_THE_PASSWORD = re.compile(r"\b(reset|change|forgot|forgotten|recover|update)\b", re.I)  # asking about it, not for it
ON_THE_PAGE = re.compile(r"\b(on|in|into) (the|this|that|your) (page|tab|site|browser|form|screen|window)\b|"
                         r"\byourself\b", re.I)

# A password box's value, as an older extension may still send it: input password "Password" (value: "hunter2")
_PASSWORD_VALUE = re.compile(r'^((?:\[\d+\] )?input password "[^"\n]*") \(value: ".*"\)', re.M)


def hide_secrets(text):
    """A password box's value never goes to the AI. The extension already hides it (content.js isSecret); this is
    for an older extension build, which still sends `input password "…" (value: "hunter2")`."""
    return _PASSWORD_VALUE.sub(r'\1 (value: "••••")', text) if text and "input password" in text else text


def site_of(url):
    """'https://www.Example.com/login?x=1' → 'example.com' ('' if there is no host)."""
    host = (urlsplit(str(url or "")).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def saved_login_for(saved, url):
    """The saved site that covers this address – the site itself or a parent domain (a login saved for
    example.com is used on members.example.com) – or ''. `saved`: the sites the side panel listed."""
    host = site_of(url)
    sites = {str(s).lower() for s in saved or ()}
    while "." in host:
        if host in sites:
            return host
        host = host.split(".", 1)[1]
    return ""


def needs_sign_in(state):
    """The latest page view shows a login wall or a password box."""
    return bool(state.login_wall) or "input password" in (state.elements or "")


def is_login_ask(state, args):
    """An ask_user that hands the sign-in to the user: flagged login=true, or – on a page that needs a sign-in –
    worded like one. It gets the "I've signed in – continue" button."""
    return bool(args.get("login")) or (needs_sign_in(state) and bool(SIGN_IN_WORDS.search(str(args.get("question", "")))))


def how_to_sign_in(state, saved_how, ask_how):
    return saved_how if state.saved_login else ask_how


def check_login_wall(state, summary):
    """Before a `done`: the page says its content needs a sign-in, so "no data / not found" is not an answer.
    Sent back once, with what to do instead. (A second done goes through: the AI may have a reason.)"""
    if state.login_check_failed or not state.login_wall:
        return None
    state.login_check_failed = True
    return WALL_REJECTED.format(wall=state.login_wall, how=how_to_sign_in(state, WALL_HOW_SAVED, WALL_HOW_ASK))


def check_password_ask(state, args):
    """Before ask_user goes out: asking for a password in the chat is never allowed (once; see the module doc)."""
    question = str(args.get("question", ""))
    if (state.password_check_failed or args.get("login") or not ASKS_PASSWORD.search(question)
            or ON_THE_PAGE.search(question) or ABOUT_THE_PASSWORD.search(question)):
        return None
    state.password_check_failed = True
    return PASSWORD_REJECTED.format(how=how_to_sign_in(state, HOW_SAVED, HOW_ASK))


def login_budget(state):
    """→ (site, refusal or None) for a `saved_login` call: refused once it was already tried MAX_TRIES times here."""
    site = site_of(state.current_url)
    tries = state.login_tries.get(site, 0)
    if tries >= MAX_TRIES:
        return site, GIVE_UP.format(n=tries, site=site or "this page")
    return site, None
