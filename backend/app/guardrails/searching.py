"""Searching again and again for something that isn't there: noted, then refused – in code.

Real runs: on IRCTC the AI looked for the calendar's "24" with find_elements "24", "24 December", "date 24", "button
24", "Thu 24", "day 24"… (20 steps); on Amazon it searched "PS5 Pro", "PlayStation 5 Pro console", "playstation 5 pro",
… six times for a product the site doesn't list (73k tokens). Each try costs a whole request (~7.7k tokens). The stuck
detector didn't catch either: find_text counts as progress, and every new search opens a new page."""

import re
from urllib.parse import parse_qs, urlparse

from app.tools.ops import READ_OPS

FIND_OPS = ("find_elements", "find_text")
EMPTY = ("(no elements", "(no text")
EMPTY_NOTE_AT = 3  # empty searches of the page in a row: a note
EMPTY_REFUSE_AT = 4  # … this many already: the next is refused
SITE_NOTE_AT = 3  # searches of one site for the same thing: a note on this one
SITE_REFUSE_AT = 4  # … this many already: the next is refused

EMPTY_NOTE = ("\n⚠ {} searches of this page found nothing ({}). Stop searching for it: it isn't on this page under any of "
              "these words. Next: read_text once to see what IS here, use another way in (a menu, a filter, the site's "
              "search), or tell the user it isn't there (done).")
EMPTY_REFUSED = ("NOT searched: {} searches of this page in a row found nothing ({}). More words won't find it. read_text once, "
                 "take another way in, or tell the user it isn't there (done).")
SITE_NOTE = ("\n⚠ This is search {} on {} for the same thing ({}). If what was asked for isn't in these results, the site "
             "probably doesn't have it: answer with done – say it isn't listed and name the closest results you saw.")
SITE_REFUSED = ("NOT searched: you already searched {} {} times for the same thing ({}). Another wording won't change what "
                "the site sells. Answer with done: say it isn't listed, and name the closest results you saw.")

# The query in a search address: amazon.in/s?k=…, google.com/search?q=…, youtube.com/results?search_query=…
QUERY_KEYS = ("k", "q", "query", "search_query", "search", "keyword", "keywords", "text", "term", "searchTerm", "field-keywords")
# Words that say nothing about WHAT is searched for.
FILLER = {"the", "a", "an", "for", "of", "on", "in", "and", "with", "to", "buy", "price", "prices", "best", "online", "cheap",
          "new", "latest", "india", "official", "near", "me"}


def host(url):
    return re.sub(r"^(www\.|m\.)", "", urlparse(url or "").netloc.lower())


def search_of(state, name, args):
    """(site, query) when this step is a search, else None: open_url of a search address, or type with submit=true."""
    if name == "open_url":
        url = str(args.get("url") or "")
        params = parse_qs(urlparse(url).query)
        query = next((params[k][0] for k in QUERY_KEYS if params.get(k) and params[k][0].strip()), "")
        return (host(url), query.strip()) if query.strip() else None
    if name == "type" and args.get("submit") and str(args.get("text") or "").strip():
        return host(state.current_url), str(args["text"]).strip()
    return None


def words(query):
    return {w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in FILLER and (len(w) >= 2 or w.isdigit())}


def same_thing(state, site, query):
    """Earlier queries on this site that look for the same thing as `query` (they share a word)."""
    mine = words(query)
    return [q for s, q in state.site_searches if s == site and words(q) & mine and q.lower() != query.lower()] + \
           [q for s, q in state.site_searches if s == site and q.lower() == query.lower()]


def check_search(state, name, args):
    """Before a step runs: the refusal text if it is one search too many, else ''."""
    if name in FIND_OPS:
        if len(state.empty_finds) >= EMPTY_REFUSE_AT:
            return EMPTY_REFUSED.format(len(state.empty_finds), ", ".join(f'"{q}"' for q in state.empty_finds))
        return ""
    found = search_of(state, name, args)
    if found and len(earlier := same_thing(state, *found)) >= SITE_REFUSE_AT:
        return SITE_REFUSED.format(found[0], len(earlier), ", ".join(f'"{q}"' for q in earlier))
    return ""


def note_search(state, name, args, result):
    """After a step ran: remember it, and → the note to add to its result ('' for none). Any other action that ran
    starts the page-search count again (the page may have changed); a read doesn't."""
    if name in FIND_OPS:
        if str(result).startswith(EMPTY):
            state.empty_finds.append(str(args.get("query") or ""))
            if len(state.empty_finds) >= EMPTY_NOTE_AT:
                return EMPTY_NOTE.format(len(state.empty_finds), ", ".join(f'"{q}"' for q in state.empty_finds))
        else:
            state.empty_finds = []
        return ""
    if name in READ_OPS:  # reading the page (the note's own advice) doesn't change what is on it
        return ""
    state.empty_finds = []
    found = search_of(state, name, args)
    if not found:
        return ""
    earlier = same_thing(state, *found)
    state.site_searches.append(found)
    if len(earlier) + 1 >= SITE_NOTE_AT:
        return SITE_NOTE.format(len(earlier) + 1, found[0], ", ".join(f'"{q}"' for q in [*earlier, found[1]]))
    return ""
