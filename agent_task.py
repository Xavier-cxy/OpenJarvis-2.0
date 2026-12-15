# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""One supervised agent task with an approval prompt, activity log and emergency stop."""
from __future__ import annotations

import json
import os
import select
import signal
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

_HOME = Path.home() / ".openjarvis"
DEFAULT_LOG = _HOME / "agent-activity.log"
DEFAULT_STOP = _HOME / "agent-stop"
APPROVAL = {"y", "yes", "oui", "o"}
PARTS = [
    {"shape": "box", "position": [0, 0.6, 0], "size": [2, 1.2, 2], "color": "#d9a066"},
    {"shape": "cone", "position": [0, 1.7, 0], "size": [2.6, 1, 2.6], "color": "#aa3333"},
]


class EmergencyStop(Exception):
    pass


@dataclass
class Step:
    name: str
    run: Callable[[], str]
    consequential: bool = False


@dataclass
class Task:
    id: str
    title: str
    steps: list[Step]


class Activity:
    def __init__(self, path: Path = DEFAULT_LOG):
        self.path = Path(path)

    def record(self, event: str, task: str, step: str = "", detail: str = "") -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task": task,
            "event": event,
            "step": step,
            "detail": str(detail)[:400],
        }
        fd = os.open(str(self.path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def recent(self, count: int = 20) -> list[str]:
        if not self.path.exists():
            return []
        return self.path.read_text(encoding="utf-8").splitlines()[-count:]


def approve(prompt: str, answers: Optional[Iterable[str]] = None,
            stop_path: Optional[Path] = None) -> bool:
    if stop_path is not None:
        check_stop(stop_path)
    if answers is not None:
        reply = next(iter(answers), "").strip().lower()
    else:
        print(prompt + " [y/N] ", end="", flush=True)
        while True:
            if stop_path is not None:
                check_stop(stop_path)
            try:
                ready, _, _ = select.select([sys.stdin], [], [], 0.25)
            except (OSError, ValueError):
                return False
            if ready:
                try:
                    reply = sys.stdin.readline().strip().lower()
                except (EOFError, KeyboardInterrupt):
                    return False
                break
    return reply in APPROVAL


def request_stop(path: Path = DEFAULT_STOP, activity: Optional[Activity] = None, task: str = "") -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text("stop\n", encoding="utf-8")
    if activity is not None:
        activity.record("stop_requested", task, detail=str(path))


def clear_stop(path: Path = DEFAULT_STOP) -> None:
    Path(path).unlink(missing_ok=True)


def check_stop(path: Path = DEFAULT_STOP, activity: Optional[Activity] = None, task: str = "") -> None:
    if Path(path).exists():
        if activity is not None:
            activity.record("stopped", task, detail="drapeau d'arrêt présent")
        raise EmergencyStop("Arrêt d'urgence demandé.")


def run_task(task: Task, approver: Optional[Callable[[str], bool]] = None,
             activity: Optional[Activity] = None, stop_path: Path = DEFAULT_STOP) -> dict:
    journal = activity if activity is not None else Activity()
    result = {"task": task.id, "status": "running", "steps": []}
    journal.record("start", task.id, detail=task.title)
    try:
        check_stop(stop_path, journal, task.id)
        for step in task.steps:
            check_stop(stop_path, journal, task.id)
            if step.consequential:
                check_stop(stop_path, journal, task.id)
                prompt = f"{task.title} : {step.name} va écrire un fichier et envoyer une commande au tableau. Continuer ?"
                journal.record("approval_requested", task.id, step.name, prompt)
                granted = approver(prompt) if approver is not None else approve(prompt, stop_path=stop_path)
                journal.record("approved" if granted else "denied", task.id, step.name)
                if not granted:
                    result["status"] = "denied"
                    journal.record("aborted", task.id, step.name, "approbation refusée")
                    return result
            try:
                detail = step.run()
            except EmergencyStop:
                raise
            except Exception as exc:
                journal.record("step_failed", task.id, step.name, f"{type(exc).__name__}: {exc}")
                result["status"] = "failed"
                return result
            check_stop(stop_path, journal, task.id)
            journal.record("step_ok", task.id, step.name, detail)
            result["steps"].append({"name": step.name, "detail": detail})
        result["status"] = "done"
        journal.record("done", task.id)
        return result
    except EmergencyStop as exc:
        result["status"] = "stopped"
        journal.record("aborted", task.id, detail=str(exc))
        return result


def _make3d_tool():
    from openjarvis.tools.make3d import Make3DTool
    return Make3DTool()


def _model_path() -> Path:
    root = Path(os.environ.get("BAREHANDS_DIR", "~/barehands")).expanduser()
    return root / "media" / "holo" / "agent-demo.glb"


def demo_task() -> Task:
    def prepare() -> str:
        if not PARTS or any(part.get("shape") != "box" and part.get("shape") != "cone" for part in PARTS):
            raise ValueError("pièces invalides")
        return f"{len(PARTS)} pièces valides"

    def build() -> str:
        outcome = _make3d_tool().execute(name="agent-demo", parts=PARTS, style="holo")
        if not outcome.success:
            raise RuntimeError(outcome.content)
        return outcome.content

    def verify() -> str:
        data = _model_path().read_bytes()
        if data[:4] != b"glTF":
            raise ValueError("GLB invalide")
        return f"GLB vérifié ({len(data)} octets)"

    return Task(
        id="demo_hologram",
        title="Construire une maison holographique",
        steps=[
            Step("prepare", prepare),
            Step("build", build, consequential=True),
            Step("verify", verify),
        ],
    )


def _on_sigint(signum, frame) -> None:
    request_stop()
    raise EmergencyStop("Arrêt d'urgence demandé (Ctrl+C).")


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "run"
    journal = Activity()
    if command == "stop":
        request_stop(activity=journal, task="cli")
        print("Arrêt d'urgence demandé.")
        return 0
    if command == "resume":
        clear_stop()
        print("Drapeau d'arrêt retiré.")
        return 0
    if command == "log":
        count = int(args[1]) if len(args) > 1 else 20
        print("\n".join(journal.recent(count)))
        return 0
    if command == "run":
        previous = signal.signal(signal.SIGINT, _on_sigint)
        try:
            result = run_task(demo_task(), activity=journal)
        finally:
            signal.signal(signal.SIGINT, previous)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] in ("done", "denied", "stopped") else 1
    print("Usage: agent_task.py run|stop|resume|log [n]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
