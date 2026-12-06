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
    MOUNT_HELPER,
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

    def test_cmake_project_builds_into_matching_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project_root = root / "sample"
            project = project_root / "src"
            project.mkdir(parents=True)
            (project_root / "conf").mkdir()
            (project_root / "bin").mkdir()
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
                    project_root / "bin" / kit / "Release" / "sample"
                ).is_file()
            )
            self.assertEqual(
                snapshot.projects[0].configuration_directory,
                str(project_root / "conf"),
            )
            self.assertTrue((project_root / "conf" / "kits.json").is_file())
            self.assertTrue(
                (project_root / "conf" / "logs" / f"{job.id}.log").is_file()
            )
            self.assertIsNone(invalid_job)

    def test_build_job_streams_log_until_completion(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "example" / "src"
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

    def test_project_options_follow_available_tools_and_targets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "options" / "src"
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
            source = root / "custom" / "src"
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
                catalog_path = root / "custom" / "conf" / "kits.json"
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

    def test_project_can_be_created_without_source_and_removed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(
                os.environ,
                {"BUILDCRATE_PROJECTS_ROOT": str(root)},
            ):
                created = self.client.post(
                    "/api/projects",
                    json={"name": "new-project"},
                )
                duplicate = self.client.post(
                    "/api/projects",
                    json={"name": "new-project"},
                )
                project_root = root / "new-project"

                self.assertEqual(created.status_code, 201)
                self.assertEqual(duplicate.status_code, 409)
                for name in ("conf", "src", "bin"):
                    self.assertTrue((project_root / name).is_dir())

                removed = self.client.delete("/api/projects/new-project")
                missing = self.client.delete("/api/projects/new-project")

        self.assertEqual(removed.status_code, 204)
        self.assertEqual(missing.status_code, 404)
        self.assertFalse(project_root.exists())

    def test_project_creation_mounts_local_source_and_removal_unmounts_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            projects_root = root / "projects"
            source = root / "source"
            source.mkdir()
            completed_mount = type("Result", (), {
                "returncode": 0,
                "stdout": "",
                "stderr": "",
            })()

            with (
                patch.dict(
                    os.environ,
                    {"BUILDCRATE_PROJECTS_ROOT": str(projects_root)},
                ),
                patch(
                    "buildctrl.projects.subprocess.run",
                    return_value=completed_mount,
                ) as run,
                patch(
                    "buildctrl.projects.os.path.ismount",
                    return_value=True,
                ),
            ):
                created = self.client.post(
                    "/api/projects",
                    json={
                        "name": "mounted-project",
                        "source_directory": str(source),
                    },
                )
                removed = self.client.delete("/api/projects/mounted-project")

        self.assertEqual(created.status_code, 201)
        self.assertEqual(removed.status_code, 204)
        commands = [call.args[0] for call in run.call_args_list]
        mount_command = next(command for command in commands if "mount" in command)
        unmount_command = next(command for command in commands if "umount" in command)
        self.assertEqual(
            mount_command,
            (
                "sudo",
                "-n",
                MOUNT_HELPER,
                "mount",
                "mounted-project",
                str(source.resolve()),
            ),
        )
        self.assertEqual(
            unmount_command,
            (
                "sudo",
                "-n",
                MOUNT_HELPER,
                "umount",
                "mounted-project",
            ),
        )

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

    def test_sudo_password_is_passed_over_stdin_for_mount_operations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            projects_root = root / "projects"
            source = root / "source"
            source.mkdir()
            completed = type("Result", (), {
                "returncode": 0,
                "stdout": "",
                "stderr": "",
            })()

            with (
                patch.dict(
                    os.environ,
                    {"BUILDCRATE_PROJECTS_ROOT": str(projects_root)},
                ),
                patch(
                    "buildctrl.projects.subprocess.run",
                    return_value=completed,
                ) as run,
                patch(
                    "buildctrl.projects.os.path.ismount",
                    return_value=True,
                ),
            ):
                created = self.client.post(
                    "/api/projects",
                    json={
                        "name": "protected-project",
                        "source_directory": str(source),
                        "sudo_password": "correct horse",
                    },
                )
                removed = self.client.request(
                    "DELETE",
                    "/api/projects/protected-project",
                    json={"sudo_password": "correct horse"},
                )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(removed.status_code, 204)
        sudo_calls = [
            call
            for call in run.call_args_list
            if call.args[0] and call.args[0][0] == "sudo"
        ]
        self.assertEqual(len(sudo_calls), 2)
        for call in sudo_calls:
            self.assertIn("-S", call.args[0])
            self.assertNotIn("correct horse", call.args[0])
            self.assertEqual(call.kwargs["input"], "correct horse\n")

    def test_output_listing_endpoint_rejects_escape(self) -> None:
        missing = self.client.get(
            "/api/projects/example/outputs",
            params={"path": "../.."},
        )
        self.assertEqual(missing.status_code, 404)
