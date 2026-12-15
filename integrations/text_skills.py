# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Compile small text recipes to allowlisted operations and verify in a fresh interpreter."""
import json
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from openjarvis.skills.types import SkillManifest, SkillStep

OPS = {"trim": ("  Basil  ", "Basil"), "uppercase": ("Basil", "BASIL"),
       "lowercase": ("Basil", "basil"), "sort lines": ("b\na","a\nb"),
       "unique lines": ("a\na\nb","a\nb")}
HELP = "Create a text skill NAME to trim then sort lines. Run with /use NAME TEXT. Inspect with /skills-local NAME."
WORKER = """import json, sys
steps, text = json.load(sys.stdin)
for op in steps:
    if op == 'trim': text = text.strip()
    elif op == 'uppercase': text = text.upper()
    elif op == 'lowercase': text = text.lower()
    elif op == 'sort lines': text = '\\n'.join(sorted(text.splitlines()))
    elif op == 'unique lines': text = '\\n'.join(dict.fromkeys(text.splitlines()))
    else: raise ValueError('Unsupported operation')
print(json.dumps(text))
"""


def run(steps, text):
    if not 1 <= len(steps) <= 5 or any(op not in OPS for op in steps) or len(text)>4000:
        raise ValueError("Unsupported recipe or input size.")
    with TemporaryDirectory() as directory:
        p = subprocess.run([sys.executable,"-I","-S","-c",WORKER], input=json.dumps([steps,text]),
                           cwd=directory,env={},text=True,capture_output=True,timeout=3,check=True)
        return json.loads(p.stdout)


def command(db, name, arg):
    db.execute("CREATE TABLE IF NOT EXISTS text_skills(name TEXT, version INTEGER, spec TEXT, PRIMARY KEY(name,version))")
    if name == "/transform":
        steps, _, data = arg.partition(": ")
        ops = steps.split(" then ")
        if not data or not 1 <= len(ops) <= 5 or any(op not in OPS for op in ops):
            return HELP
        label = "auto-" + "-".join(op.replace(" ","-") for op in ops)
        result = command(db, "/create-text", label + " " + steps)
        if not ("already verified" in result or result.startswith("Verified and saved")):
            return result
        return command(db, "/use", label + " " + data)
    label, _, body = arg.partition(" ")
    row = db.execute("SELECT version,spec FROM text_skills WHERE name=? ORDER BY version DESC LIMIT 1",(label,)).fetchone()
    if name=="/skills-local":
        if label:
            return row[1] if row else "Unknown text skill."
        return HELP + "\n" + ", ".join(r[0] for r in db.execute("SELECT DISTINCT name FROM text_skills ORDER BY name"))
    if name=="/use":
        if not row:
            return "Unknown text skill. " + HELP
        return run(json.loads(row[1])["operations"],body)
    ops = body.lower().split(" then ")
    if not re.fullmatch("[a-z][a-z0-9-]{0,99}",label) or not 1<=len(ops)<=5 or any(op not in OPS for op in ops):
        return "Available operations: " + ", ".join(OPS)
    if row and json.loads(row[1])["operations"]==ops:
        return f"{label} v{row[0]} already verified."
    version = row[0]+1 if row else 1
    sample = "  Sage\nbasil\nbasil  "
    expected = sample
    tests = []
    for op in ops:
        example, answer = OPS[op]
        if run([op],example)!=answer:
            return "Skill test failed."
        tests.append([op,example,answer])
        expected = run([op],expected)
    if run(ops,sample)!=expected or run(ops,"")!="":
        return "Skill composition test failed."
    manifest = SkillManifest(name=label,version=str(version),description=" then ".join(ops),
                             steps=[SkillStep(tool_name=op) for op in ops])
    spec = json.loads(manifest.manifest_bytes())
    spec.update(operations=ops,instructions="/use "+label+" TEXT", permissions=[], dependencies=["Python standard library"],
                tests=tests,examples=[[sample,expected]], limitations="Text only, up to 4000 characters.",
                history=list(range(1,version+1)))
    db.execute("INSERT INTO text_skills VALUES(?,?,?)",(label,version,json.dumps(spec,ensure_ascii=False)))
    return f"Verified and saved {label} v{version}. Use /use {label} TEXT."
