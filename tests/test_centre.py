# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openjarvis.jarvis_routing.centre import router


class CentreTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"JARVIS_PERSONAL_DB": str(Path(directory) / "test.db")}))
        app = FastAPI()
        app.include_router(router)
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 1234)))

    def action(self, command, value="", project="default"):
        return self.client.post("/v1/centre/action", json={"command": command, "value": value, "expected_project": project})

    def test_scope_and_memory_permissions(self):
        self.action("remember", "Plant lettuce")
        self.assertEqual(self.client.get("/v1/centre/project").json()["records"][0]["text"], "Plant lettuce")
        self.action("memory", "semantic off")
        self.assertEqual(self.client.get("/v1/centre/project").json()["records"], [])
        self.action("project", "garden")
        self.assertEqual(self.action("task", "wrong project").status_code, 409)
        self.assertEqual(self.client.get("/v1/centre/project").json()["records"], [])

    def test_guards(self):
        self.assertEqual(self.client.get("/v1/centre/project", headers={"Origin": "https://example.org"}).status_code, 403)
        self.assertEqual(self.client.get("/v1/centre/project", headers={"Host": "example.org"}).status_code, 403)
        self.assertEqual(self.client.post("/v1/centre/action", data={"command": "task"}).status_code, 415)

    def test_workflow_and_model(self):
        self.assertIn("Verified", self.action("workflow", "shout trim then uppercase").json()["result"])
        self.assertEqual(self.action("run", "shout hello").json()["result"], "HELLO")
        part = {"shape": "box", "color": "#00ffff", "size": [1,1,1], "position": [0,0,0]}
        self.assertEqual(self.client.post("/v1/centre/model", json={"parts":[part]}).content[:4], b"glTF")
        part["size"][1] = -1
        self.assertEqual(self.client.post("/v1/centre/model", json={"parts":[part]}).status_code, 422)

    def test_image_requires_valid_data(self):
        response = self.client.post("/v1/centre/consult", json={"instruction":"image","content":"Describe","image":"invalid"})
        self.assertEqual(response.status_code, 422)
