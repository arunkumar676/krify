"""fill_form: the pure parts – find a form field by its name, check what it shows, judge a submit.

The tool itself (ToolsMixin.fill_form in tools/actions.py) fills every field the AI listed with no AI call in
between, checks each one by reading the form back, and presses the form's Submit button only when every check
passes. These helpers work on the TaskState only (no browser), so they are testable on their own.
"""

import re

from app.context.element_list import element_label
from app.guardrails import safety
from app.guardrails.element_match import label_matches
from app.guardrails.forms import FORM_ERROR, SUBMIT_WORDS

MAX_FIELDS = 30  # fields one fill_form call may fill
WAIT_TRIES = 3  # a disabled field (opens after an earlier choice): look again this many times
WAIT_SECONDS = 0.8
YES = re.compile(r"^\s*(yes|y|true|on|1|checked|tick(ed)?|check|agree|accept(ed)?|select(ed)?)\s*$", re.I)
NO = re.compile(r"^\s*(no|n|false|off|0|unchecked|untick(ed)?|uncheck|clear)\s*$", re.I)
# After a submit: the page says it worked.
SUCCESS = re.compile(r"\b(success\w*|submitted|saved|created|added|thank(s| you)|received|sent|updated|"
                     r"registered|booked|confirmed|completed|done)\b", re.I)
# fill_form was asked to send the same form with the same values again, after the first submit wasn't reported as failed.
ALREADY_SUBMITTED = ('Not filled: you already submitted "{}" with these same values in this task and the page showed no '
                     "error, so submitting it again would send it twice. Report the result with done (say what the page "
                     "showed – or that it showed no confirmation message), or ask_user if the user has to decide.")
FIELD_ROLE = re.compile(r"^(input|textarea|select|dropdown|clickable|combobox|checkbox|radio)\b")
# A date value, and a box that takes one (by its type or its words: IRCTC's "DD/MM/YYYY", "Journey date") → set_date.
ISO_DATE = re.compile(r"^\s*\d{4}-\d{1,2}-\d{1,2}\s*$")
DATE_WORDS = re.compile(r"\b(dates?|datetime|dd\s*/\s*mm|mm\s*/\s*dd|yyyy|calendar|check-?in|check-?out|departure|"
                        r"depart on|return on|journey|dob|birth)\b", re.I)
# A text box that opens a list as you type (IRCTC's From/To stations, cities, airports) → type with choose.
SUGGESTS = re.compile(r"opens (menu|list)|menu▸|list▸|\bcombobox\b|autocomplete", re.I)
# A submit button that searches: the results are what the task wants, so it never ends the task by itself.
SEARCH_BUTTON = re.compile(r"\b(search|find|show|check availability|look ?up|go)\b", re.I)
NO_LIST = "no suggestion list appeared"


def _norm(text):
    return " ".join(str(text or "").lower().replace("…", "").split()).strip(" \"'*:")


def form_fields(state):
    return (state.form or {}).get("fields") or []


def find_field(state, name, taken=()):
    """The form field the AI calls `name` → (element id, its [Form] entry or None, kind), or None.
    Looks in the [Form] checklist first (exact label, then a label that contains / fits the name), then at
    any field-like element whose label or hint fits (a form the checklist missed). `taken`: ids already
    used by this call (two fields never get the same box)."""
    want = _norm(name)
    if not want:
        return None
    fields = [f for f in form_fields(state) if str(f.get("id")) not in taken]
    for test in (lambda lab: lab == want,
                 lambda lab: len(want) >= 3 and (want in lab or (len(lab) >= 3 and lab in want)),
                 lambda lab: label_matches(name, [lab])):
        for f in fields:
            if test(_norm(f.get("label"))):
                return f.get("id"), f, f.get("kind") or "text"
    # Not in the checklist: a field-like element with that label, or with "field: <name>" as its hint.
    hints = {m.group(1): m.group(2) for m in re.finditer(r'^\s*\[(\d+)\] .*· hint: "field: ([^"]*)"', state.view_text or "", re.M)}
    for m in re.finditer(r'^\[(\d+)\] (.*)$', state.elements or "", re.M):
        element_id, line = m.group(1), m.group(2)
        if element_id in taken or not FIELD_ROLE.match(line):
            continue
        names = [safety.visible_text(line), hints.get(element_id, "")]
        if any(n and (_norm(n) == want or label_matches(name, [n])) for n in names):
            kind = ("choice" if re.search(r"\b(checkbox|radio)\b", line) else
                    "dropdown" if re.match(r"(select|dropdown|clickable|combobox)\b", line) else
                    "date" if re.search(r"\b(date|time|datetime-local)\b", line) else "text")
            return int(element_id), None, kind
    return None


def radio_option(state, value, near_id):
    """The radio/checkbox element whose own label is `value` (a radio group's choice), nearest to the
    group's first element `near_id` → its id, or None."""
    found = []
    for m in re.finditer(r'^\[(\d+)\] input (radio|checkbox) "([^"]*)"', state.elements or "", re.M):
        if _norm(m.group(3)) == _norm(value) or label_matches(value, [m.group(3)]):
            found.append(int(m.group(1)))
    try:
        near = int(near_id)
    except (TypeError, ValueError):
        near = 0
    return min(found, key=lambda i: abs(i - near)) if found else None


def is_checked(state, element_id):
    line = safety.element_line(state.elements, element_id)
    return "(checked)" in line


def field_line(state, element_id):
    """The element's flat line plus its page-view line (the flat line has no states such as "(menu▸)")."""
    shown = re.search(rf"^\s*\[{element_id}\] .*$", state.view_text or "", re.M)
    return f"{safety.element_line(state.elements, element_id)} {shown.group(0) if shown else ''}"


def auto_choose(state, args):
    """A plain type into a box that opens a suggestion list (IRCTC From/To, IndiGo cities) → the same type with
    choose = its text, so the suggestion is clicked in the same call. In a real run the AI typed "Rajahmundry",
    never clicked "RAJAHMUNDRY - RJY", and the search failed (a box like that stays empty until one is clicked).
    Not with submit, a choose of its own, or a search box (Amazon's/Google's suggestions are optional); a search box typed
    with Enter loses a choose the AI gave it."""
    text = str(args.get("text") or "").strip()
    line = field_line(state, args.get("element"))
    if args.get("choose") and args.get("submit") and re.search(r"search", line, re.I):
        # A search box with Enter: the typed words ARE the search. Amazon: choose clicked the suggestion
        # "wireless mouse hp" and the results were for that (real run) – so no suggestion is picked.
        return {k: v for k, v in args.items() if k != "choose"}
    if args.get("choose") or args.get("submit") or not text or len(text) > 60:
        return args
    if not SUGGESTS.search(line) or not re.search(r"\b(input|combobox|textbox)\b", line) or re.search(r"search", line, re.I):
        return args
    return {**args, "choose": text}


def step_for(state, element_id, field, kind, value, choose=""):
    """The action that puts `value` into the field → (op, args) or (None, reason it can't be done).
    A date box with a YYYY-MM-DD value → set_date; a text box that opens a suggestion list → type with choose
    (the AI's `choose`, else the value itself)."""
    label = element_label(state.elements, element_id) or (field or {}).get("label", "")
    line = field_line(state, element_id)
    if ISO_DATE.match(value) and kind in ("date", "text") and (kind == "date" or DATE_WORDS.search(f"{label} {line}")):
        return "set_date", {"element": element_id, "label": label, "date": value.strip()}
    if kind == "text" and (choose or SUGGESTS.search(line)):
        return "type", {"element": element_id, "label": label, "text": value, "choose": choose or value}
    if kind == "file":
        return None, "a file upload – you have to choose the file yourself"
    if kind == "dropdown":
        return "select_option", {"element": element_id, "label": label, "option": value}
    if kind == "choice":
        line = safety.element_line(state.elements, element_id)
        if "radio" in line or not (YES.match(value) or NO.match(value)):
            option = radio_option(state, value, element_id)
            if option is None:
                return None, f'no choice "{value}" found'
            if is_checked(state, option):
                return "skip", "already chosen"
            return "click", {"element": option, "label": element_label(state.elements, option)}
        want_on = bool(YES.match(value))
        if is_checked(state, element_id) == want_on:
            return "skip", "already " + ("ticked" if want_on else "unticked")
        return "click", {"element": element_id, "label": label}
    return "type", {"element": element_id, "label": label, "text": value}


def value_ok(field, kind, wanted, line=""):
    """Does the field now show the value it was given? field: its fresh [Form] entry (None: judge by the
    element line). The form cuts long values to ~30 characters, so a cut-off start counts."""
    if field is None:
        shown = re.search(r'\(value: "([^"]*)"', line or "")
        if kind == "choice":
            return ("(checked)" in line) == (not NO.match(wanted))
        return bool(shown) and (_norm(wanted) in _norm(shown.group(1)) or _norm(shown.group(1)) in _norm(wanted))
    now, want = _norm(field.get("value")), _norm(wanted)
    if kind == "choice":
        if YES.match(wanted):
            return bool(field.get("filled"))
        if NO.match(wanted):
            return not field.get("filled")
        return bool(field.get("filled")) and (now == want or label_matches(wanted, [field.get("value", "")]))
    if not field.get("filled"):
        return False
    if now == "••••" or kind == "date":  # a password is never shown; dates come back in the site's format
        return True
    if kind == "dropdown":
        return now == want or want in now or now in want or label_matches(wanted, [field.get("value", "")])
    return now == want or (len(now) >= 10 and want.startswith(now)) or want in now


def submit_button(state, text=""):
    """The form's submit button → element id, or None. `text`: the button the AI named ("Save Activity");
    it must be the form's own submit button, or a button whose label reads like one (Save, Submit, Apply…)."""
    form = state.form or {}
    submits = [str(i) for i in form.get("submits") or []]
    candidates = []
    for m in re.finditer(r'^\[(\d+)\] (.*)$', state.elements or "", re.M):
        element_id, line = m.group(1), m.group(2)
        label = safety.visible_text(line)
        if element_id in submits or (re.match(r"(button|input (submit|button))\b", line) and SUBMIT_WORDS.search(label)):
            candidates.append((element_id, label))
    if text:
        for element_id, label in candidates:
            if _norm(label) == _norm(text) or label_matches(text, [label]):
                return int(element_id)
        return None
    for element_id, _ in candidates:
        if element_id in submits:
            return int(element_id)
    return None


def form_errors(state):
    """The form's own error messages now: 'Form error – …' status parts and per-field errors."""
    errors = [p[len(FORM_ERROR):] for p in (state.page_status or "").split(" | ") if p.startswith(FORM_ERROR)]
    errors += [f'{f.get("label")}: {f["error"]}' for f in form_fields(state) if f.get("error")]
    return errors


def submit_key(url, form, items):
    """What "this form with these values" is, for not sending it twice: the page address (no #fragment, no trailing
    slash), the form's name and the field → value pairs fill_form was given."""
    values = tuple(sorted((_norm(i.get("field")), _norm(i.get("value"))) for i in items))
    return str(url or "").split("#")[0].rstrip("/"), str((form or {}).get("name") or ""), values


def form_cleared(state, filled):
    """Did the submit reset the form? filled: [(field name, kind, value)] of what fill_form typed or chose. True when
    every one of them is found again and no longer shows that value (empty, or the site's default) – most sites clear a
    form they have sent. False when one still shows it, one can't be found, or nothing was filled."""
    if not filled:
        return False
    for name, kind, value in filled:
        found = find_field(state, name)
        if not found:
            return False
        element_id, field, _ = found
        if value_ok(field, kind, value, safety.element_line(state.elements, element_id)):
            return False
    return True


def after_submit(before_url, before_form, state, problems, filled=()):
    """Did the submit go through? → ("ok", what the page said) / ("cleared", "") / ("failed", why) / ("unsure", "").
    problems: blocking_status() of the page now. "cleared": no confirmation anywhere, but the form is still there with
    every field we filled reset – the usual sign of a form that was sent (see form_cleared)."""
    errors = form_errors(state)
    if errors or problems:
        return "failed", "; ".join(errors) or problems
    shown = (((state.page_changes or {}) if isinstance(state.page_changes, dict) else {}).get("texts") or {}).get("shown") or []
    said = next((t for t in [*shown, *(state.page_status or "").split(" | ")] if SUCCESS.search(t or "")), "")
    form = state.form or {}
    gone = not form or (form.get("name") != (before_form or {}).get("name"))
    if said or state.current_url != before_url or gone:
        return "ok", said[:200]
    if form_cleared(state, filled):
        return "cleared", ""
    return "unsure", ""
