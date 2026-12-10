"""The side panel's readable text for each tool call, e.g. '🖱️ Click [12]'."""


def describe(name, args):
    """Readable step text for the side panel, e.g. 'click [12]'."""
    match name:
        case "open_url": return f"🌐 Open {args.get('url')}"
        case "click":
            where = f"cell {args['cell']}" if args.get("cell") else f"[{args.get('element')}]"
            count = str(args.get("count") or 1)
            word = "Right-click" if args.get("button") == "right" else {"2": "Double-click", "3": "Triple-click"}.get(count, "Click")
            return f"🖱️ {word} {where}"
        case "drag":
            return f"✋ Drag [{args.get('from_element')}] → [{args.get('to_element')}]"
        case "hover": return f"👆 Hover over [{args.get('element')}]"
        case "type":
            enter = " + Enter" if args.get("submit") else ""
            text = "••••" if args.get("_secret") else args.get("text")  # a password box: never shown (see do_action)
            pick = f" and choose \"{args['choose']}\"" if args.get("choose") else ""
            return f"⌨️ Type \"{text}\" into [{args.get('element')}]{pick}{enter}"
        case "press_key":
            times = f" × {args.get('repeat')}" if str(args.get("repeat") or 1) not in ("1", "0") else ""
            return f"⌨️ Press {args.get('key')}{times}"
        case "type_here": return f"⌨️ Type \"{args.get('text')}\" where the cursor is"
        case "go_to_cell": return f"📍 Go to cell {args.get('cell')}"
        case "read_cells": return f"📊 Read cells {args.get('cells')}"
        case "scroll":
            where = f" the box at [{args['element']}]" if args.get("element") is not None else ""
            return f"↕️ Scroll{where} {args.get('direction')}"
        case "select_option": return f"📋 Choose \"{args.get('option')}\" in [{args.get('element')}]"
        case "set_date": return f"📅 Set [{args.get('element')}] to {args.get('date')}"
        case "new_tab": return f"🗂️ New tab: {args.get('url')}"
        case "switch_tab": return f"🗂️ Switch to tab {args.get('tab')}"
        case "close_tab": return f"🗂️ Close tab {args.get('tab')}"
        case "go_back": return "⬅️ Go back"
        case "reload": return "🔄 Reload"
        case "wait": return f"⏳ Wait {args.get('seconds')}s"
        case "saved_login": return f"🔑 Sign in with the saved login for {args.get('site') or 'this site'}"
        case "get_page_info" | "get_elements": return "👀 Look at the page"
        case "find_elements": return f"🔎 Looking for \"{args.get('query')}\""
        case "find_text": return f"🔎 Searching the page for \"{args.get('query')}\""
        case "video": return f"🎬 Video: {args.get('action')} {args.get('value') or ''}".rstrip()
        case "read_text": return "📖 Read the whole page" if args.get("scope") == "page" else "📖 Read the screen"
        case "read_article":
            if args.get("whole"):
                return "📰 Read the whole article" + (f" from paragraph {args['from']}" if args.get("from") else "")
            if args.get("from") is None and args.get("to") is None:
                return "📰 Read the article's outline"
            return f"📰 Read the article, paragraphs {args.get('from') or 1}–{args.get('to') or 'end'}"
        case "ask_site_bot": return f"💬 Ask the site's chat bot: {args.get('question') or ''}".rstrip()
        case "read_transcript":
            if args.get("whole"):
                return "📝 Read the whole transcript" + (f" from part {args['from']}" if args.get("from") else "")
            if args.get("from") is None and args.get("to") is None:
                return "📝 Read the video's transcript outline"
            return f"📝 Read the transcript, parts {args.get('from') or 1}–{args.get('to') or 'end'}"
        case "inspect": return f"🔍 Looking closer at [{args['ref']}]" if args.get("ref") else "🔍 Looking at the page structure"
        case "sheet_query": return f"📊 Ask the sheet: {args.get('sql')}"
        case _: return f"{name} {args}"
