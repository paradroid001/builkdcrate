import json
import os
import tempfile
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from .main import app
from .projects import (
    _build_records,
    _build_records_lock,
    get_build_log,
    get_project_snapshot,
    start_project_build,
)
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
        self.assertIn('name="source_directory"', response.text)
        self.assertIn('id="source-directory"', response.text)
        self.assertNotIn('name="crate_directory"', response.text)
        self.assertIn("Compilation", response.text)
        self.assertIn("Runtime Testing", response.text)
        self.assertIn("GCC", response.text)
        self.assertIn('href="/static/themes.css?v=2"', response.text)
        self.assertIn('data-theme-select', response.text)
        self.assertIn("Terminal Green", response.text)
        self.assertIn("Solarized Dark", response.text)
        self.assertIn("Dracula", response.text)
        self.assertIn("Synthwave", response.text)
        self.assertIn("Industrial Amber", response.text)
        self.assertIn("Midnight Blue", response.text)
        self.assertIn("Forest", response.text)
        self.assertIn("Rose Light", response.text)
        self.assertIn("Paper", response.text)

    def test_theme_assets_are_served(self) -> None:
        css = self.client.get("/static/themes.css")
        javascript = self.client.get("/static/themes.js")

        self.assertEqual(css.status_code, 200)
        for theme in (
            "nord",
            "solarized-dark",
            "solarized-light",
            "dracula",
            "synthwave",
            "amber",
            "midnight",
            "forest",
            "rose",
            "paper",
        ):
            self.assertIn(f'[data-theme="{theme}"]', css.text)
        self.assertEqual(javascript.status_code, 200)
        self.assertIn("window.localStorage", javascript.text)
        self.assertIn("[...select.options]", javascript.text)

    def test_dashboard_links_to_separate_project_page(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".crates" / "sample" / "src"
            source.mkdir(parents=True)
            (source / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(sample LANGUAGES CXX)\n"
            )

            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                dashboard = self.client.get("/dashboard/")
                project = self.client.get("/dashboard/projects/sample")
                missing = self.client.get("/dashboard/projects/missing")

        self.assertEqual(dashboard.status_code, 200)
        self.assertIn('href="/dashboard/projects/sample"', dashboard.text)
        self.assertNotIn("build-console", dashboard.text)
        self.assertEqual(project.status_code, 200)
        self.assertIn("<h1>sample</h1>", project.text)
        self.assertIn("build-console", project.text)
        self.assertIn("run-tests", project.text)
        self.assertIn("test-chart", project.text)
        self.assertIn("duration-chart", project.text)
        self.assertIn("tests-chart", project.text)
        self.assertIn("duration-legend", project.text)
        self.assertIn("point.kit", project.text)
        self.assertEqual(missing.status_code, 404)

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

    def test_cmake_project_builds_into_matching_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project_root = root / ".crates" / "sample"
            project = project_root / "src"
            project.mkdir(parents=True)
            crate = project_root / "crate"
            (crate / "conf").mkdir(parents=True)
            (crate / "bin").mkdir()
            (project / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(sample LANGUAGES CXX)\n"
                "add_executable(sample main.cpp)\n"
            )
            (project / "main.cpp").write_text(
                "int main() { return 0; }\n"
            )

            with patch.dict(
                os.environ,
                {
                    "BUILDCRATE_PROJECTS_ROOT": str(root),
                },
            ):
                snapshot = get_project_snapshot()
                kit = snapshot.projects[0].kits[0]
                job = start_project_build("sample", kit, "Release")
                invalid_job = start_project_build("../sample", "linux", "Debug")

            self.assertEqual(snapshot.projects[0].name, "sample")
            self.assertRegex(kit, r"^linux-gcc-\d")
            self.assertIsNotNone(job)
            assert job is not None
            self.assertEqual(job.kit, kit)
            self.assertEqual(job.variant, "Release")
            self.assertEqual(job.target, "all")
            for _ in range(200):
                update = get_build_log(job.id)
                assert update is not None
                if update.finished:
                    break
                time.sleep(0.01)
            self.assertEqual(update.status, "succeeded")
            self.assertTrue(
                (
                    crate / "bin" / kit / "Release" / "sample"
                ).is_file()
            )
            self.assertEqual(
                snapshot.projects[0].configuration_directory,
                str(crate / "conf"),
            )
            self.assertTrue((crate / "conf" / "kits.json").is_file())
            self.assertTrue(
                (crate / "logs" / f"{job.id}.log").is_file()
            )
            self.assertTrue((crate / "history.json").is_file())
            self.assertIsNone(invalid_job)

    def test_build_job_streams_log_until_completion(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / ".crates" / "example" / "src"
            project.mkdir(parents=True)
            (project / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(stream LANGUAGES CXX)\n"
                "add_executable(hello main.cpp)\n"
            )
            (project / "main.cpp").write_text("int main() { return 0; }\n")

            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                kit = self.client.get("/api/projects").json()["projects"][0]["kits"][0]
                response = self.client.post(
                    "/api/projects/example/build",
                    json={"kit": kit, "variant": "Debug", "target": "hello"},
                )
                self.assertEqual(response.status_code, 202)
                job = response.json()
                offset = 0
                log = ""
                for _ in range(100):
                    update = self.client.get(
                        f"/api/logs/{job['id']}",
                        params={"offset": offset},
                    )
                    self.assertEqual(update.status_code, 200)
                    payload = update.json()
                    log += payload["log"]
                    offset = payload["next_offset"]
                    if payload["finished"]:
                        break
                    time.sleep(0.05)

                listing = self.client.get(
                    "/api/projects/example/outputs",
                    params={"path": f"{kit}/Debug"},
                )
                with _build_records_lock:
                    _build_records.pop(job["id"], None)
                persisted = self.client.get(
                    f"/api/logs/{job['id']}",
                    params={"offset": 0},
                )

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(persisted.status_code, 200)
        self.assertTrue(persisted.json()["finished"])
        self.assertIn(
            "hello",
            [entry["name"] for entry in listing.json()["entries"]],
        )

        self.assertTrue(payload["finished"])
        self.assertEqual(payload["status"], "succeeded")
        self.assertIn("$ cmake", log)
        self.assertIn("Built target hello", log)

    def test_build_job_can_run_tests_and_return_graphable_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".crates" / "tested" / "src"
            source.mkdir(parents=True)
            (source / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(tested LANGUAGES CXX)\n"
                "enable_testing()\n"
                "add_executable(always_true main.cpp)\n"
                "add_test(NAME always_true COMMAND always_true)\n"
            )
            (source / "main.cpp").write_text("int main() { return 0; }\n")

            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                kit = self.client.get("/api/projects").json()["projects"][0]["kits"][0]
                response = self.client.post(
                    "/api/projects/tested/build",
                    json={
                        "kit": kit,
                        "variant": "Debug",
                        "target": "all",
                        "run_tests": True,
                    },
                )
                job = response.json()
                for _ in range(100):
                    update = self.client.get(
                        f"/api/logs/{job['id']}"
                    ).json()
                    if update["finished"]:
                        break
                    time.sleep(0.05)
                second_response = self.client.post(
                    "/api/projects/tested/build",
                    json={
                        "kit": kit,
                        "variant": "Release",
                        "target": "all",
                    },
                )
                second_job = second_response.json()
                for _ in range(100):
                    second_update = self.client.get(
                        f"/api/logs/{second_job['id']}"
                    ).json()
                    if second_update["finished"]:
                        break
                    time.sleep(0.05)
                history_response = self.client.get(
                    "/api/projects/tested/history"
                )
                history_file = root / ".crates" / "tested" / "crate" / "history.json"
                stored_history = json.loads(history_file.read_text())

        self.assertTrue(job["run_tests"])
        self.assertEqual(update["status"], "succeeded")
        self.assertEqual(update["tests"]["total"], 1)
        self.assertEqual(update["tests"]["passed"], 1)
        self.assertEqual(update["tests"]["failed"], 0)
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(history_response.json()["project"], "tested")
        self.assertEqual(len(history_response.json()["builds"]), 2)
        self.assertGreater(
            history_response.json()["builds"][0]["duration_seconds"],
            0,
        )
        self.assertEqual(
            [item["variant"] for item in stored_history["builds"]],
            ["Debug", "Release"],
        )
        self.assertEqual(stored_history["builds"][0]["status"], "succeeded")
        self.assertEqual(stored_history["builds"][0]["tests"]["total"], 1)
        self.assertIsNone(stored_history["builds"][1]["tests"])

    def test_project_options_follow_available_tools_and_targets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".crates" / "options" / "src"
            source.mkdir(parents=True)
            (source / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(options LANGUAGES CXX)\n"
                "add_executable(primary main.cpp)\n"
                "add_library(helper STATIC helper.cpp)\n"
            )
            (source / "main.cpp").write_text("int main() { return 0; }\n")
            (source / "helper.cpp").write_text("int helper() { return 1; }\n")

            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                kit = self.client.get("/api/projects").json()["projects"][0]["kits"][0]
                response = self.client.get(
                    "/api/projects/options/options",
                    params={"kit": kit, "variant": "Debug"},
                )
                invalid_target = self.client.post(
                    "/api/projects/options/build",
                    json={
                        "kit": kit,
                        "variant": "Debug",
                        "target": "not-a-target",
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(invalid_target.status_code, 400)
        options = response.json()
        self.assertRegex(options["kits"][0], r"^linux-gcc-\d")
        self.assertIn("Debug", options["variants"])
        self.assertIn("primary", options["targets"])
        self.assertIn("helper", options["targets"])

    def test_project_kit_catalog_is_recreated_and_customizable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".crates" / "custom" / "src"
            source.mkdir(parents=True)
            (source / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(custom LANGUAGES CXX)\n"
            )

            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                first = get_project_snapshot()
                catalog_path = (
                    root / ".crates" / "custom" / "crate" / "conf" / "kits.json"
                )
                catalog = json.loads(catalog_path.read_text())
                catalog["kits"] = [{
                    "name": "custom-linux",
                    "c_compiler": os.environ.get("CC", "/usr/bin/gcc"),
                    "cxx_compiler": os.environ.get("CXX", "/usr/bin/g++"),
                    "command_prefix": [],
                }]
                catalog_path.write_text(json.dumps(catalog))
                second = get_project_snapshot()

        self.assertRegex(first.projects[0].kits[0], r"^linux-gcc-\d")
        self.assertEqual(second.projects[0].kits, ["custom-linux"])

    def test_project_creation_uses_symlink_and_local_crate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            marker = source / "keep.txt"
            marker.write_text("keep")
            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                created = self.client.post(
                    "/api/projects",
                    json={
                        "name": "new-project",
                        "source_directory": str(source),
                    },
                )
                duplicate = self.client.post(
                    "/api/projects",
                    json={
                        "name": "new-project",
                        "source_directory": str(source),
                    },
                )
                project_root = root / ".crates" / "new-project"

                self.assertEqual(created.status_code, 201)
                self.assertEqual(duplicate.status_code, 409)
                self.assertTrue((project_root / "src").is_symlink())
                self.assertEqual((project_root / "src").readlink(), source.resolve())
                self.assertTrue((project_root / "crate").is_dir())
                for name in ("conf", "bin"):
                    self.assertTrue((project_root / "crate" / name).is_dir())
                self.assertEqual(
                    created.json()["source_directory"],
                    str(project_root / "src"),
                )
                self.assertEqual(
                    self.client.get("/api/projects").json()["projects_root"],
                    str(root.resolve()),
                )

                removed = self.client.delete("/api/projects/new-project")
                missing = self.client.delete("/api/projects/new-project")

            self.assertEqual(removed.status_code, 204)
            self.assertEqual(missing.status_code, 404)
            self.assertFalse(project_root.exists())
            self.assertEqual(marker.read_text(), "keep")

    def test_project_creation_requires_existing_source_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(os.environ, {"BUILDCRATE_PROJECTS_ROOT": str(root)}):
                missing_source = self.client.post(
                    "/api/projects",
                    json={
                        "name": "invalid",
                        "source_directory": str(root / "missing"),
                    },
                )
                omitted_source = self.client.post(
                    "/api/projects",
                    json={"name": "invalid"},
                )
            self.assertEqual(missing_source.status_code, 400)
            self.assertIn(
                "source directory does not exist",
                missing_source.json()["detail"],
            )
            self.assertEqual(omitted_source.status_code, 422)
            self.assertFalse((root / ".crates" / "invalid").exists())

    def test_broken_project_source_can_be_repaired(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_source = root / "original-source"
            replacement_source = root / "replacement-source"
            original_source.mkdir()
            replacement_source.mkdir()
            (replacement_source / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.25)\n"
                "project(repaired LANGUAGES CXX)\n"
            )

            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                created = self.client.post(
                    "/api/projects",
                    json={
                        "name": "repair-me",
                        "source_directory": str(original_source),
                    },
                )
                self.assertEqual(created.status_code, 201)
                original_source.rename(root / "missing-source")

                broken = self.client.get("/api/projects").json()["projects"][0]
                dashboard = self.client.get("/dashboard/").text
                invalid_repair = self.client.patch(
                    "/api/projects/repair-me/source",
                    json={"source_directory": str(root / "missing")},
                )
                after_invalid_repair = self.client.get(
                    "/api/projects"
                ).json()["projects"][0]
                repaired = self.client.patch(
                    "/api/projects/repair-me/source",
                    json={"source_directory": str(replacement_source)},
                )

            self.assertFalse(broken["source_available"])
            self.assertEqual(
                broken["source_target"],
                str(original_source.resolve()),
            )
            self.assertIn("Source link is broken.", dashboard)
            self.assertIn("repair-project-source", dashboard)
            self.assertEqual(invalid_repair.status_code, 400)
            self.assertFalse(after_invalid_repair["source_available"])
            self.assertEqual(
                after_invalid_repair["source_target"],
                broken["source_target"],
            )
            self.assertEqual(repaired.status_code, 200)
            self.assertTrue(repaired.json()["source_available"])
            self.assertEqual(
                repaired.json()["source_target"],
                str(replacement_source.resolve()),
            )
            self.assertTrue(repaired.json()["buildable"])

    def test_directory_listing_endpoint_returns_child_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "source").mkdir()
            (root / "file.txt").write_text("not a directory")

            response = self.client.get(
                "/api/directories",
                params={"path": str(root)},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["path"], str(root.resolve()))
        self.assertEqual(
            response.json()["entries"],
            [{"name": "source", "path": str((root / "source").resolve())}],
        )

    def test_output_listing_endpoint_rejects_escape(self) -> None:
        missing = self.client.get(
            "/api/projects/example/outputs",
            params={"path": "../.."},
        )
        self.assertEqual(missing.status_code, 404)
