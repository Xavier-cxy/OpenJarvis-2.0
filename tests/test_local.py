# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Offline regression checks for the OpenJarvis and barehands integration."""
import json
import math
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from modes import clicky
import jarvis_mac

from openjarvis.core.registry import EngineRegistry, ToolRegistry
from openjarvis.core.types import Message, Role, ToolCall
from openjarvis.engine import fallback
from openjarvis.tools.make3d import _SHAPES, _unit_mesh, build_glb


class LocalTests(unittest.TestCase):
    def test_registration(self):
        self.assertTrue(EngineRegistry.contains("fallback"))
        self.assertTrue(ToolRegistry.contains("board"))
        self.assertTrue(ToolRegistry.contains("make3d"))

    def test_mesh_winding_and_volume(self):
        for shape in _SHAPES:
            with self.subTest(shape=shape):
                vertices, normals, triangles = _unit_mesh(shape)
                volume = 0
                for a, b, c in triangles:
                    u = [y - x for x, y in zip(vertices[a], vertices[b])]
                    v = [y - x for x, y in zip(vertices[a], vertices[c])]
                    cross = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
                    self.assertGreater(math.hypot(*cross), 1e-10)
                    self.assertGreater(sum(x * y for x, y in zip(cross, normals[a])), 0)
                    volume += sum(x * y for x, y in zip(cross, vertices[a])) / 6
                self.assertGreater(volume, 0)

    def test_glb_contains_one_mesh_per_part(self):
        data = build_glb([{"shape": shape, "position": [i, 0, 0]} for i, shape in enumerate(_SHAPES)])
        self.assertEqual(struct.unpack_from("<4sII", data), (b"glTF", 2, len(data)))
        size, kind = struct.unpack_from("<I4s", data, 12)
        self.assertEqual(kind, b"JSON")
        doc = json.loads(data[20:20 + size])
        self.assertEqual(len(doc["meshes"]), len(_SHAPES))
        positions = doc["accessors"][::3]
        self.assertAlmostEqual(max(a["max"][0] for a in positions) - min(a["min"][0] for a in positions), 1)
        self.assertTrue(all(-0.5 <= x <= 0.5 for a in positions for x in a["min"] + a["max"]))

    def test_provider_order_and_empty_responses(self):
        env = {"FALLBACK_ORDER": "gemini,nvidia,ollama", "GEMINI_API_KEY": "fake", "NIM_API_KEY": "fake"}
        with patch.dict(os.environ, env, clear=True), patch.object(fallback, "_load_dotenv"), patch.object(fallback, "logger"):
            engine = fallback.FallbackEngine()
            seen = []

            def respond(prov, messages, temperature, limit, kwargs):
                seen.append(prov.name)
                if prov.name != "ollama":
                    raise fallback.EngineConnectionError("test failure")
                return {"content": "local answer"}

            with patch.object(engine, "_generate_one", side_effect=respond):
                self.assertEqual(engine.generate([Message(role=Role.USER, content="Hi")], model="test")["content"], "local answer")
            self.assertEqual(seen, ["gemini", "nvidia", "ollama"])
            with patch.object(engine, "_native_ollama") as native:
                native.return_value.generate.return_value = {"content": ""}
                provider = engine._providers[-1]
                with self.assertRaises(fallback.EngineConnectionError):
                    engine._generate_one(provider, [Message(role=Role.USER, content="Hi")], 0, 32, {})
                result = engine._generate_one(provider, [Message(role=Role.TOOL, content="Finished")], 0, 32, {})
                self.assertEqual(result["content"], "Done.")

    def test_board_router_held_out_accuracy(self):
        router = runpy.run_path(str(jarvis_mac.JARVIS / "neurons/board_router.py"))
        _, held_out = router["make_data"]()
        texts, expected = zip(*held_out)
        network = router["Net"].load()
        predicted = network.predict(router["featurize"](texts)).argmax(axis=1)
        accuracy = sum(int(actual) == label for actual, label in zip(predicted, expected)) / len(expected)
        self.assertGreaterEqual(accuracy, 0.85)

    def test_clicky_region_and_detailed_answer(self):
        def capture(command, **kwargs):
            self.assertIn("-i", command)
            Path(command[-1]).write_bytes(b"fake png")

        with patch.object(clicky.subprocess, "run", side_effect=capture):
            with patch.object(clicky, "FallbackEngine") as engine:
                generate = engine.return_value.generate
                generate.return_value = {"content": "  Click File.  "}
                self.assertEqual(clicky.ask_about_screen("Where?", region=True, detailed=True), "Click File.")
                messages = generate.call_args.args[0]
                self.assertIn("concrete steps", messages[0].content)
                self.assertEqual(messages[1].images, ["ZmFrZSBwbmc="])

    def test_vision_payload_uses_only_gemini(self):
        providers = [fallback._Provider(name, "https://example.invalid/v1", None, "test", 1)
                     for name in ("ollama", "nvidia", "gemini")]
        with patch.object(fallback, "_build_providers", return_value=providers):
            engine = fallback.FallbackEngine()
        question = Message(role=Role.USER, content="What is this?", images=["dGVzdA=="])
        with patch.object(engine, "_generate_one", return_value={"content": "A window"}) as generate:
            engine.generate([question], model="test")
        self.assertEqual(generate.call_args.args[0].name, "gemini")
        outgoing = engine._messages_for([question])[0]
        self.assertEqual(outgoing["content"][1]["image_url"]["url"], "data:image/png;base64,dGVzdA==")
        self.assertNotIn("images", outgoing)
        self.assertEqual(engine._providers_for([Message(role=Role.USER, content="Hi")]), providers)
        engine._providers = providers[:2]
        with self.assertRaises(fallback.EngineConnectionError):
            engine.generate([question], model="test")

    def test_gemini_thought_signature_round_trip(self):
        signature = {"google": {"thought_signature": "mock-signature"}}
        call = {
            "id": "call_1",
            "function": {"name": "board", "arguments": '{"action":"explode"}'},
            "extra_content": signature,
        }
        provider = fallback._Provider("gemini", "https://example.invalid/v1", "fake", "test", 1)
        with patch.object(fallback, "_build_providers", return_value=[provider]):
            engine = fallback.FallbackEngine()
        with patch.object(fallback.httpx, "Client") as client:
            response = client.return_value.__enter__.return_value.post.return_value
            response.json.return_value = {"choices": [{"message": {"tool_calls": [call]}}]}
            result = engine.generate([Message(role=Role.USER, content="Explode")], model="test")
        follow_up = Message(role=Role.ASSISTANT, tool_calls=[ToolCall(**result["tool_calls"][0])])
        outgoing = engine._messages_for([follow_up])
        self.assertEqual(outgoing[0]["tool_calls"][0]["extra_content"], signature)

    def test_board_server_accepts_and_serves_model(self):
        with TemporaryDirectory() as directory:
            board = Path(directory)
            source = Path(os.environ.get("BAREHANDS_SOURCE", "~/barehands")).expanduser()
            for filename in ("server.py", "stage.html"):
                (board / filename).write_bytes((source / filename).read_bytes())
            server = runpy.run_path(str(board / "server.py"))
            with server["ThreadingHTTPServer"](("127.0.0.1", 0), server["Handler"]) as http:
                worker = Thread(target=http.serve_forever, daemon=True)
                worker.start()
                try:
                    base = f"http://127.0.0.1:{http.server_port}"
                    (board / "barehands.json").write_text(json.dumps({"port": http.server_port}))
                    with patch.object(jarvis_mac, "BOARD", board), patch.object(jarvis_mac.webbrowser, "open") as browser:
                        jarvis_mac.launch_board(overlay=True)
                        browser.assert_called_once_with(base + "/stage.html?res=640x480&role=render")
                    with patch.dict(os.environ, {"BAREHANDS_DIR": str(board), "BAREHANDS_URL": base}):
                        result = ToolRegistry.get("make3d")().execute(
                            name="castle", parts=[{"shape": "box"}, {"shape": "wedge", "position": [0, 1, 0]}]
                        )
                        self.assertTrue(result.success, result.content)
                        launcher = Path(jarvis_mac.__file__)
                        demo = subprocess.run([sys.executable, str(launcher), "demo"], capture_output=True, text=True)
                        self.assertEqual(demo.returncode, 0, demo.stdout + demo.stderr)
                        self.assertTrue((board / "media/holo/chateau-jarvis.glb").is_file())
                        with urlopen(base + "/media/holo/castle.glb", timeout=5) as response:
                            self.assertEqual(response.read(4), b"glTF")
                        self.assertTrue(ToolRegistry.get("board")().execute(action="explode").success)
                finally:
                    http.shutdown()
                    worker.join()


if __name__ == "__main__":
    unittest.main()
