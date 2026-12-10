"""Per-task state: what the agent knows about the task in progress and the page it's on.

One TaskState per Agent (side-panel connection). start() resets it IN PLACE when the user sends a
message – it's never replaced, because a message that answers Krify's question (ask_user) carries
on with the same task: its goal, plan, notes and what was read and done so far are kept. The
connection's own things (the chat, the callbacks, the session switches) live on Agent.

The guardrails/verification/progress functions take a TaskState as their first argument.
"""

from dataclasses import dataclass, field


@dataclass(slots=True)  # slots: a mistyped field name raises instead of quietly adding a new one
class TaskState:
    # ---- The task: shown to the AI at every step so it keeps the goal in view. Kept while the user
    # answers a question (start(continuing=True)).
    task_text: str = ""
    product_text: str = ""  # the user's own words, for the wrong-product checks
    goal: str = ""
    plan: list = field(default_factory=list)
    done_when: str = ""
    plan_approved: bool = False  # has the user signed off on the current plan?
    notes: list = field(default_factory=list)
    sites: set = field(default_factory=set)  # sites seen this task – a new one triggers a plan check
    seen: list = field(default_factory=list)  # everything read from pages this task – used by the fact check
    actions: list = field(default_factory=list)  # (op, args, result) that really ran – checked against "I have …" claims
    form_edit: dict | None = None  # {url, name}: a form Krify started filling and hasn't submitted yet
    leave_warned: set = field(default_factory=set)  # steps that would leave that form, refused once already
    text_urls: set = field(default_factory=set)  # addresses whose Unrestricted page text the AI got (VIEW_MODE=hybrid)
    submitted: set = field(default_factory=set)  # forms fill_form submitted this task that the page didn't report as failed:
    # (address, form name, the values) – the same values are not sent again (tools/form_fill.py submit_key)
    login_tries: dict = field(default_factory=dict)  # site -> `saved_login` calls this task (guardrails/login.py MAX_TRIES)

    # ---- This run: reset every time the user sends a message.
    turn_start: int = 0  # len(actions) when the user's latest message came in
    idle_steps: int = 0  # steps in a row that made no progress (stuck detector)
    last_read: str = ""  # newest read_text result, to catch reading the same text again
    note_warnings: set = field(default_factory=set)  # wrong-product warnings already given (the 2nd try is saved)
    product_check_failed: bool = False  # final answer sent back once for not naming the product
    fact_check_failed: bool = False
    filter_check_failed: bool = False
    claim_check_failed: bool = False
    handoff_check_failed: bool = False
    login_check_failed: bool = False  # a "nothing found" answer on a login wall was sent back once
    password_check_failed: bool = False  # a question asking for a password in the chat was sent back once
    ask_login: bool = False  # the question being sent hands the sign-in to the user (the panel shows a Continue button)
    ui_check_failed: bool = False
    article_read: tuple | None = None  # (paragraphs read, total, next unread) from read_article (verification/article.py)
    article_check_failed: bool = False  # a summary of a partly read article was sent back once
    transcript_read: tuple | None = None  # (parts read, total, next unread) from read_transcript (verification/transcript.py)
    transcript_check_failed: bool = False  # a summary of a partly read transcript was sent back once
    ask_tried: bool = False  # YouTube's Ask (video action ask) was called this task (verification/transcript.py check_ask_first)
    ask_first_nudged: bool = False  # read_transcript before Ask was refused once
    bot_asked: bool = False  # the site's chat bot answered (ask_site_bot) this task: the answer must say so (OutputMixin.finish)
    bot_questions: list = field(default_factory=list)  # what the bot was asked this task: once each (guardrails/site_bot.py)
    bot_url: str = ""  # the page it was asked on …
    bot_seen_at: int = 0  # … and len(seen) after its reply: a number read on another page later was checked there
    bot_steps: int = 0  # steps on a page with a 💬 CHAT BOT line before asking it: from 8, header() tips to ask it
    empty_finds: list = field(default_factory=list)  # page searches in a row that found nothing (guardrails/searching.py)
    site_searches: list = field(default_factory=list)  # (site, query) of each site search this task (guardrails/searching.py)
    choice_asked: bool = False  # Krify asked the user to pick the site's language (guardrails/choices.py)
    bot_first_tried: bool = False  # Krify asked the site's bot itself before the AI acted (guardrails/site_bot.py bot_first_args)
    transcript_tried: bool = False  # read_transcript was called this task (check_transcript_first)
    transcript_first_nudged: bool = False  # Ask for a task that wants the exact words was refused once
    page_status: str = ""  # the page's own [Status] line as of the last page view
    views: list = field(default_factory=list)  # page views since the last step began: "" = read, else why not (check_unreadable)
    unreadable_steps: int = 0  # steps in a row whose page views all failed (the extension can't read the page)
    view_error: str = ""  # why the newest page view failed
    form: dict | None = None  # the form being filled in the latest view (pageview.View.form)
    submit_guarded: set = field(default_factory=set)  # (form name, empty fields) a Save click was already refused for
    current_url: str = ""
    scrolls: dict = field(default_factory=dict)  # url (+ " box") -> {"total", "idle" (scrolls that showed nothing new), "views" seen}
    edit_allowed: bool = False  # the user allowed editing a Google Sheet/Doc in this task
    recent_steps: list = field(default_factory=list)  # for the repeat detector
    last_cell: str = ""
    boost_next: bool = True  # the first reply (interpreting the raw task) gets more thought
    trail: list = field(default_factory=list)  # (page key, title) after each action that changed the page – loop detection
    loop_warnings: int = 0
    loop_question: str = ""  # set when it's still looping after a warning: stop and ask the user

    # ---- The latest page view: overwritten by every page view, never reset between tasks.
    elements: str = ""  # latest numbered element list, used by the safety check
    view_text: str = ""  # the latest page view as the AI reads it (structured lines with field hints)
    records: dict = field(default_factory=dict)
    page_changes: dict | None = None  # what the last action changed on the page (+ / - / ~, verification/changes.py)  # long lists' items the view left out (pageview.get_records)
    open_list: tuple | None = None  # the open custom dropdown list in the latest view (pageview.View.open_list)
    unrestricted: bool = False  # the side panel's Unrestricted switch, as of the latest page view
    login_wall: str = ""  # the page's notice that its content needs a sign-in ("for members"), as of the latest view
    saved_login: str = ""  # the saved-login site that covers the latest page ("" = none; guardrails/login.py)
    current_title: str = ""
    last_typed_line: str = ""

    def start(self, task, continuing):
        """A new message from the user. continuing: it answers Krify's question (ask_user), so carry on
        with the same task; otherwise it's a new task. Agent.run() resets its own (connection) parts."""
        if continuing:  # same task: keep the goal, plan, notes and what was read so far
            self.product_text = f"{self.product_text} {task}"
            self.task_text = f"{self.task_text}\n(You asked the user; they answered: {task})"
            self.seen.append(task)
        else:
            self.product_text = task
            self.task_text, self.notes, self.sites = task, [], set()
            self.goal, self.plan, self.done_when = "", [], ""
            self.plan_approved = False
            self.actions = []
            self.seen = [task]  # numbers the user gave count as known
            self.form_edit, self.leave_warned = None, set()
            self.text_urls = set()
            self.submitted = set()
            self.login_tries = {}
            # the site's chat bot: asked once per task – an answer to ask_user is the same task
            self.bot_asked, self.bot_questions, self.bot_url, self.bot_seen_at = False, [], "", 0
            self.bot_steps, self.bot_first_tried = 0, False
            self.choice_asked = False  # the user's pick of the site's language comes as an answer: same task
            self.empty_finds, self.site_searches = [], []
        self.idle_steps = 0
        self.last_read = ""
        self.note_warnings = set()
        self.product_check_failed = False
        self.fact_check_failed = False
        self.filter_check_failed = False
        self.claim_check_failed = False
        self.handoff_check_failed = False
        self.login_check_failed = self.password_check_failed = self.ask_login = False
        self.turn_start = len(self.actions)
        self.page_status = ""
        self.views, self.unreadable_steps, self.view_error = [], 0, ""
        self.ui_check_failed = False
        self.article_read, self.article_check_failed = None, False
        self.transcript_read, self.transcript_check_failed = None, False
        self.ask_tried = self.ask_first_nudged = False
        self.transcript_tried = self.transcript_first_nudged = False
        self.current_url = ""
        self.scrolls = {}
        self.edit_allowed = False
        self.form, self.submit_guarded = None, set()
        self.recent_steps = []
        self.last_cell = ""
        self.boost_next = True
