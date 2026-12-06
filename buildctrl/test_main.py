import json
import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from .main import app
from .tooling import get_tool_snapshot


class BuildctrlEndpointsTests(TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_api_returns_tool_snapshot(self) -> None:
        response = self.client.get("/api/")

        self.assertEqual(response.status_code, 200)
        snapshot = response.json()
        self.assertEqual(
            set(snapshot["tools"]),
            {"compilation", "building", "documentation", "runtime_testing"},
        )
        gcc = next(
            tool for tool in snapshot["tools"]["compilation"]
            if tool["command"] == "gcc"
        )
        self.assertTrue(gcc["available"])
        self.assertIsNotNone(gcc["version"])
        doxygen = next(
            tool for tool in snapshot["tools"]["documentation"]
            if tool["command"] == "doxygen"
        )
        self.assertTrue(doxygen["available"])
        emcc = next(
            tool for tool in snapshot["tools"]["compilation"]
            if tool["command"] == "emcc"
        )
        self.assertTrue(emcc["available"])

    def test_dashboard_renders_same_tool_categories(self) -> None:
        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("Buildcrate tools", response.text)
        self.assertIn("Compilation", response.text)
        self.assertIn("Runtime Testing", response.text)
        self.assertIn("GCC", response.text)

    def test_root_redirects_to_dashboard(self) -> None:
        response = self.client.get("/", follow_redirects=False)

        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers["location"], "/dashboard/")

    def test_catalog_can_add_new_tool_without_code_changes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "future-compiler"
            executable.write_text("#!/bin/sh\necho future-compiler 1.2.3\n")
            executable.chmod(0o755)
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({
                "search_roots": [directory],
                "tools": [{
                    "name": "Future compiler",
                    "category": "compilation",
                    "command": "future-compiler",
                }],
            }))

            with patch.dict(
                os.environ,
                {"BUILDCTRL_TOOL_CATALOG": str(catalog)},
            ):
                snapshot = get_tool_snapshot()

        tool = snapshot.tools.compilation[0]
        self.assertEqual(tool.path, str(executable))
        self.assertEqual(tool.version, "future-compiler 1.2.3")
