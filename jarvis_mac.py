# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Launch OpenJarvis and barehands on this Mac."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

JARVIS = Path.home() / "OpenJarvis"
BOARD = Path.home() / "barehands"


def launch_board(overlay: bool) -> None:
    config = BOARD / "barehands.json"
    port = int(json.loads(config.read_text()).get("port", 8794)) if config.exists() else 8794
    base = f"http://127.0.0.1:{port}"
    stage = f"{base}/stage.html?res=640x480"
    if overlay:
        stage += "&role=render"

    def board_ready() -> bool:
        try:
            with urlopen(base + "/stage.html", timeout=0.5) as response:
                return "barehands" in response.read().decode("utf-8", errors="replace").lower()
        except (URLError, TimeoutError):
            return False

    if board_ready():
        webbrowser.open(stage)
        return

    process = subprocess.Popen(["python3", "server.py"], cwd=BOARD)
    try:
        for _ in range(30):
            if process.poll() is not None:
                raise SystemExit("Le serveur barehands s’est arrêté au démarrage.")
            if board_ready():
                webbrowser.open(stage)
                break
            time.sleep(0.2)
        else:
            raise SystemExit("Le serveur barehands ne répond pas.")
        print("Serveur holographique actif. Ctrl+C pour l’arrêter.", flush=True)
        process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()


def main() -> int:
    if sys.argv[1:] == ["centre"]:
        print("Open http://127.0.0.1:8766/centre once the server starts.", flush=True)
        return subprocess.call([str(JARVIS / ".venv/bin/python"), "-m", "modes.centre"],
                               cwd=Path(__file__).resolve().parent)
    if sys.argv[1:2] == ["slack"]:
        return subprocess.call([str(JARVIS / ".venv/bin/python"), "-m", "phone.slack"],
                               cwd=Path(__file__).resolve().parent)
    if sys.argv[1:2] in (["lumadeck"], ["clicky"]):
        root = Path(__file__).resolve().parent
        return subprocess.call([str(JARVIS / ".venv/bin/python"), "-m", "modes.clicky", *sys.argv[2:]], cwd=root)
    if sys.argv[1:2] in (["doctor"],["briefing"],["device"]):
        return subprocess.call([str(JARVIS / ".venv/bin/python"), "-m", "modes.capabilities", *sys.argv[1:]],
                               cwd=Path(__file__).resolve().parent)
    parser = argparse.ArgumentParser(description=__doc__, epilog="Screen and Mac controls: lumadeck --help. Owner-only phone chat: slack.")
    parser.add_argument("mode", choices=("normal", "voice", "holo", "demo", "vr"))
    parser.add_argument("--overlay", action="store_true", help="Ouvre uniquement la vue de rendu.")
    args = parser.parse_args()
    if args.overlay and args.mode != "holo":
        parser.error("--overlay requiert le mode holo.")
    if args.mode == "vr":
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
        from functools import partial
        directory = Path(__file__).resolve().parent / "modes/vr"
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(directory))) as server:
            url = f"http://127.0.0.1:{server.server_port}/"
            print(url, flush=True)
            webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    if args.mode == "holo":
        launch_board(args.overlay)
        return 0
    if args.mode == "demo":
        model = Path(__file__).resolve().parent / "models/chateau.json"
        code = (
            "import json, sys; from pathlib import Path; "
            "from openjarvis.tools.make3d import Make3DTool; "
            "result = Make3DTool().execute(**json.loads(Path(sys.argv[1]).read_text())); "
            "print(result.content); sys.exit(0 if result.success else 1)"
        )
        return subprocess.call([str(JARVIS / ".venv/bin/python"), "-c", code, str(model)], cwd=JARVIS)
    flags = ["--voice"] if args.mode == "voice" else []
    return subprocess.call([str(JARVIS / ".venv/bin/jarvis"), "chat", *flags], cwd=JARVIS)


if __name__ == "__main__":
    raise SystemExit(main())
