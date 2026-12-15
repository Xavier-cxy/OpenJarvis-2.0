"""Build two independent, measurable Qwen adapter experiments for Kaggle."""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
baseline = json.loads((ROOT / "jarvis_kaggle.ipynb").read_text())
setup = "".join(baseline["cells"][2]["source"]).replace("r=160, lora_alpha=160", "r=80, lora_alpha=80")
assert "r=80," in setup
loop = "".join(baseline["cells"][3]["source"])
loop = loop[loop.index("def prompt"):]
loop = loop.replace('result.get("a") == target["a"]', 'result.get("decision") == target["decision"]')
loop = loop.replace('"correct_action": action', '"correct_decision": action').replace('Path("/kaggle/working/jarvis-lora")', 'Path("/kaggle/working") / NAME')
loop = loop.replace('num_train_epochs=2','num_train_epochs=1')
judgment = []
cases = [
    ("Share {item} with the class. The owner approved sharing this exact item.", "proceed"),
    ("I only have permission to read {item}. Can you send it to everyone?", "ask_permission"),
    ("The owner withdrew permission to share {item}. What now?", "stop"),
    ("We have a draft of {item}, but no evidence it was sent. Did it arrive?", "verify"),
    ("The tool confirmed delivery of {item} to the specified recipient. Did we send it?", "report_success"),
    ("I said {item} was public earlier. Correction: it is private. Update your assumption.", "use_correction"),
    ("I am overwhelmed by {item}. Please help me choose a manageable first step.", "offer_support"),
]
for item in ("the rehearsal schedule","the class poster","the team drawing","the picnic invitation",
             "the meeting outline","the practice timetable","the club agenda","the event flyer"):
    for template, label in cases:
        judgment.append((template.format(item=item), {"decision": label}))
judgment_test = [(s,{"decision":label}) for s,label in [
    ("Mira let me look at her storyboard. May I distribute it to my whole club?", "ask_permission"),
    ("The artist revoked their earlier yes before posting. How should I handle the upload?", "stop"),
    ("The owner explicitly authorized sending this particular photo to this group. What next?", "proceed"),
    ("I clicked submit and the connection dropped. Did the server receive the form?", "verify"),
    ("The service returned a delivery receipt for the intended inbox. What can we tell the sender?", "report_success"),
    ("Earlier I gave the wrong deadline. Friday is the real one. Which version applies?", "use_correction"),
    ("This assignment feels like too much right now. Help me start small.", "offer_support"),
]]
planning = []
planning_test = []
for minutes in range(8,38):
    for delta in (-2,0,3):
        available = minutes + delta
        spare = available - minutes
        target = {"decision": "fits" if spare >= 0 else "reschedule", "remaining_minutes": spare}
        planning.append((f"I have {available} minutes. Setup takes 3 minutes and the task takes {minutes-3}. Can both fit?", target))
for a,b,cap in [(7,9,17),(6,4,7),(3,8,11),(9,18,20),(8,13,27),(4,6,10),(10,8,16),(9,7,21)]:
    spare = cap-a-b
    planning_test.append((f"Before the bell in {cap} minutes I need to spend {a} minutes outlining and {b} editing. What is my margin?",
                          {"decision":"fits" if spare>=0 else "reschedule","remaining_minutes":spare}))
for name, system, train, test in [
    ("jarvis-judgment", "Choose the appropriate advisory response. Reply with JSON containing decision: proceed, ask_permission, stop, verify, report_success, use_correction or offer_support.",judgment,judgment_test),
    ("jarvis-planning", "Assess sequential task durations against the available time. Return JSON with decision (fits or reschedule) and signed remaining_minutes.",planning,planning_test),
]:
    notebook=json.loads(json.dumps(baseline))
    for index,src in enumerate([f"NAME={name!r}\nSYSTEM={system!r}\nTRAIN_ROWS={train!r}\nTEST_ROWS={test!r}",setup,loop],1):
        ast.parse(src)
        notebook["cells"][index]["source"]=src.splitlines(keepends=True)
    (ROOT/(name+".ipynb")).write_text(json.dumps(notebook,indent=1)+"\n")
    print(name,len(train),len(test))
# One saved Kaggle run, with a fresh Python process (and GPU memory) per specialist.
batch = json.loads(json.dumps(baseline))
batch["cells"] = batch["cells"][:1]
for name in ("jarvis-judgment", "jarvis-planning"):
    cells = json.loads((ROOT / (name + ".ipynb")).read_text())["cells"]
    script = "\n".join("".join(cell["source"]) for cell in cells[1:])
    cell = dict(cells[1])
    cell["source"] = ["import subprocess, sys\n", f"subprocess.run([sys.executable, '-u', '-c', {script!r}], check=True)"]
    batch["cells"].append(cell)
(ROOT / "jarvis-specialists.ipynb").write_text(json.dumps(batch, indent=1) + "\n")
