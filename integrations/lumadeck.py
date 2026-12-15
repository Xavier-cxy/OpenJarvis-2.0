# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Execute a user's explicit desktop request locally on macOS."""
import re
import subprocess

APPS = {
    "finder": ("Finder", "com.apple.finder"),
    "textedit": ("TextEdit", "com.apple.TextEdit"),
    "calculator": ("Calculator", "com.apple.calculator"),
    "notes": ("Notes", "com.apple.Notes"),
    "safari": ("Safari", "com.apple.Safari"),
    "preview": ("Preview", "com.apple.Preview"),
    "calendar": ("Calendar", "com.apple.iCal"),
    "reminders": ("Reminders", "com.apple.reminders"),
    "music": ("Music", "com.apple.Music"),
    "mail": ("Mail", "com.apple.mail"),
}
KEYS = {"copy": "c", "select all": "a", "find": "f", "undo": "z"}
HELP = """Jarvis LumaDeck • Mac controls
Open Calculator
Open TextEdit and type Garden plan
Type Water the mint in TextEdit
Click the Clear button in Calculator
Scroll down in Safari
Select all in TextEdit
Shortcuts: copy, select all, find, undo.
Apps: """ + ", ".join(app for app, _ in APPS.values())

# User text and labels are arguments, never executable source.
SCRIPT = """
function run(argv) {
    const [action, bundle, value] = argv;
    const app = Application(bundle);
    app.activate();
    const events = Application("System Events");
    const processes = events.applicationProcesses.whose({bundleIdentifier: bundle});
    const target = processes.first();
    for (let n = 0; n < 25 && (!target.exists() || !target.frontmost()); n++) delay(0.1);
    if (!target.exists() || !target.frontmost()) throw Error("Target app did not become active.");
    if (action === "click") {
        const window = target.windows.first();
        if (!window.exists()) throw Error("No active window.");
        const buttons = window.entireContents().filter(el => {
            try {
                return el.role() === "AXButton" && el.enabled() &&
                    [el.name(), el.description()].some(s => s && s.toLowerCase() === value.toLowerCase());
            } catch (_) { return false; }
        });
        if (buttons.length !== 1) throw Error("Expected one matching button, found " + buttons.length + ".");
        buttons[0].actions.byName("AXPress").perform();
        return "Pressed " + value + ".";
    }
    if (!target.frontmost()) throw Error("The active app changed.");
    if (action === "page") events.keyCode(value === "down" ? 121 : 116);
    else events.keystroke(value, {using: "command down"});
    return "Sent the requested keystroke to " + target.name() + ".";
}
"""


def parse(text):
    patterns = (
        (r"(?:open|launch|ouvre) TextEdit (?:and type|and write|et écris) (.+)", "draft"),
        (r"(?:type|write|écris) (.+) (?:in|dans) TextEdit", "draft"),
        (r"(?:open|launch|ouvre) (.+?)", "open"),
        (r"(?:click|press) (?:the )?(.+?) button in (.+)", "click"),
        (r"scroll (up|down) in (.+)", "page"),
        (r"(copy|select all|find|undo) in (.+)", "key"),
    )
    for pattern, action in patterns:
        match = re.fullmatch(pattern, text, re.I | re.S)
        if not match:
            continue
        args = match.groups()
        name = "textedit" if action == "draft" else args[-1].casefold()
        if name not in APPS:
            continue
        value = "" if action == "open" else args[0]
        if action == "key":
            value = KEYS[value.casefold()]
        if action == "page":
            value = value.casefold()
        return action, name, value
    return None


def handle(text):
    text = text.strip()
    explicit = text.casefold().split(maxsplit=1)[:1] == ["/mac"]
    if explicit:
        text = text[4:].strip()
    request = parse(text)
    if not request:
        return HELP if explicit else None
    action, name, value = request
    app, bundle = APPS[name]
    if len(value) > 20000:
        return "Use up to 20,000 characters per desktop command."
    try:
        if action == "draft":
            subprocess.run(["/usr/bin/open", "-f"], input=value, text=True, check=True,
                           capture_output=True, timeout=12)
            return "Opened your text in a new TextEdit document."
        if action == "open":
            subprocess.run(["/usr/bin/open", "-b", bundle], check=True, capture_output=True, timeout=12)
            return f"Opened {app}."
        result = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-", action, bundle, value],
                                input=SCRIPT, capture_output=True, text=True, check=True, timeout=90)
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        return f"{app} timed out. Check its window before retrying."
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr or ""
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        return f"Mac control failed in {app}. {detail.strip()[:350]} Check the terminal’s Automation or Accessibility permission in System Settings."
    except (OSError, ValueError):
        return f"Could not run the macOS control for {app}."
