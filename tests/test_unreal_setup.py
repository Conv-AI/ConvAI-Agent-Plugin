import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from argparse import Namespace
from unittest.mock import Mock, patch
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / "shared/skills/convai-unreal-setup/scripts/unreal.py"
spec = importlib.util.spec_from_file_location("unreal_setup", SCRIPT)
setup = importlib.util.module_from_spec(spec)
with patch.object(sys, "dont_write_bytecode", True):
    spec.loader.exec_module(setup)


class UnrealSetupTests(unittest.TestCase):
    def test_sign_in_precedes_authoring_and_points_to_native_flow(self):
        skill = SCRIPT.parents[1]
        steps = (skill / "SKILL.md").read_text(encoding="utf-8")
        instructions = (skill / "references/windows.md").read_text(encoding="utf-8")
        self.assertLess(steps.index("references/windows.md#runtime-sign-in"),
                        steps.index("workspace authoring"))
        flow = instructions.split("## Runtime sign-in", 1)[1].split("\n## ", 1)[0]
        self.assertLess(flow.index("GetConvaiRuntimeStatus"), flow.index("OpenConvaiSignIn"))
        self.assertIn("Connect Convai Account", flow)

    def test_sdk_options_reuses_marketplace_and_never_replaces_it(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = Path(folder, "UE")
            plugin = engine / "Engine/Plugins/Marketplace/ConvAI"
            project = Path(folder, "Example/Example.uproject")
            setup.create(project, engine_version="5.9")
            args = Namespace(action="sdk-options", engine=None, require_release=False,
                             cloud_avatars=False, github=None)
            with patch.object(setup, "selected_engine", return_value=(engine, None, "5.9")), \
                    patch.object(setup, "chosen", return_value=None), \
                    patch.object(setup, "github_package", return_value=None) as lookup:
                options = setup.run_project(args, project)
                self.assertEqual(options["fab"], setup.FAB)
                self.assertIsNone(options["github"])
                lookup.assert_called_once_with("5.9")
                lookup.side_effect = TimeoutError("offline")
                self.assertIn("githubError", setup.run_project(args, project))
                self.assertFalse((project.parent / "Plugins").exists())
                quick = plugin / "Content/Skills/ConvaiQuickStart.uasset"
                quick.parent.mkdir(parents=True)
                quick.touch()
                descriptor = plugin / "ConvAI.uplugin"
                descriptor.write_text('{"EngineVersion":"5.9.0"}')
                lookup.reset_mock()
                self.assertTrue(setup.run_project(args, project)["compatible"])
                args.action, args.github = "install-sdk", "4.0.0-beta.98"
                self.assertEqual(setup.run_project(args, project), {"reused": str(plugin)})
                descriptor.write_text('{"EngineVersion":"5.8.0"}')
                with self.assertRaisesRegex(ValueError, "existing Convai"):
                    setup.run_project(args, project)
                lookup.assert_not_called()

    def test_release_search_excludes_other_minors_prereleases_and_sources(self):
        def page(items, more=False):
            stream = io.BytesIO(json.dumps(items).encode())
            stream.headers = {"Link": 'next; rel="next"'} if more else {}
            return stream
        def release(tag, name, **extra):
            return dict(tag_name=tag, assets=[dict(name=name, digest="sha256:" + "f"*64,
                                                     state="uploaded")], **extra)
        name = "Convai-UE5.9.zip"
        first = [release("7", name, draft=True), release("6", name, prerelease=True),
                 release("5", "Convai-UE5.8.zip"), release("4", "Convai-UE5.9-marketplace-no-binaries.zip")]
        with patch.object(setup.urllib.request, "urlopen", side_effect=[
                page(first, True), page([release("3", name), release("2", name)])]):
            self.assertEqual(setup.github_package("5.9")["release"], "3")
        bad = release("3", name)
        bad["assets"][0]["digest"] = None
        with patch.object(setup.urllib.request, "urlopen", return_value=page([bad])):
            with self.assertRaisesRegex(ValueError, "digest"):
                setup.github_package("5.9")

    def test_github_install_checks_approved_tag_and_windows_payload(self):
        def archive(version, binaries):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as z:
                z.writestr("Convai/ConvAI.uplugin", json.dumps({"EngineVersion": version}))
                z.writestr("Convai/Content/Skills/ConvaiQuickStart.uasset", "skill")
                if binaries:
                    for filename in ("UnrealEditor-Convai.dll", "UnrealEditor.modules"):
                        z.writestr("Convai/Binaries/Win64/" + filename, "fixture")
            return data.getvalue()
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, "github_package") as lookup, \
                patch.object(setup.urllib.request, "urlopen") as download:
            project = Path(folder, "Sample.uproject")
            package = dict(release="4.1", url="https://example.invalid", asset="Convai-UE5.9.zip")
            lookup.return_value = package
            with self.assertRaisesRegex(ValueError, "changed"):
                setup.install(project, "5.9", github="4.0")
            download.assert_not_called()
            for version, binaries, problem in [("5.8.0", True, "different Unreal"),
                                               ("5.9.0", False, "binaries"), ("5.9.0", True, None)]:
                content = archive(version, binaries)
                package["sha256"] = hashlib.sha256(content).hexdigest()
                download.return_value = io.BytesIO(content)
                if problem:
                    with self.assertRaisesRegex(ValueError, problem):
                        setup.install(project, "5.9", github="4.1")
                    self.assertEqual(list((project.parent / "Plugins").iterdir()), [])
                else:
                    result = setup.install(project, "5.9", github="4.1")
                    self.assertEqual(Path(result["installed"]), project.parent / "Plugins/ConvAI")
                    self.assertEqual(result["release"], "4.1")

    def test_launcher_fallback_respects_engine_version(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(setup.os.environ, {"PROGRAMDATA": folder}):
            root = Path(folder) / "Engines" / "UE_5.9"
            manifest = Path(folder) / "Epic/UnrealEngineLauncher/LauncherInstalled.dat"
            manifest.parent.mkdir(parents=True)
            entries = [{"AppName": "UE_5.8", "InstallLocation": str(root.parent / "UE_5.8")},
                       {"AppName": "UE_5.9", "InstallLocation": str(root)}]
            manifest.write_text(json.dumps({"InstallationList": entries}), encoding="utf-8-sig")
            exe = root / "Engine/Binaries/Win64/UnrealEditor.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            version = root / "Engine/Build/Build.version"
            version.parent.mkdir()
            version.write_text('{"MajorVersion":5,"MinorVersion":9}')
            registry = Mock()
            registry.OpenKey.side_effect = FileNotFoundError
            with patch.dict("sys.modules", {"winreg": registry}):
                self.assertEqual(setup.resolve_engine("5.9", None), (root, exe, "5.9"))
                version.write_text('{"MajorVersion":5,"MinorVersion":8}')
                with self.assertRaisesRegex(ValueError, "targets UE 5.9"):
                    setup.resolve_engine("5.9", None)

    def test_launcher_ignores_ambiguous_and_invalid_installations(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(setup.os.environ, {"PROGRAMDATA": folder}):
            manifest = Path(folder) / "Epic/UnrealEngineLauncher/LauncherInstalled.dat"
            manifest.parent.mkdir(parents=True)
            for entries in (None, [None], [{"AppName": "UE_5.9", "InstallLocation": "relative"}],
                            [{"AppName": "UE_5.9", "InstallLocation": str(Path(folder) / n)} for n in ("a", "b")]):
                manifest.write_text(json.dumps({"InstallationList": entries}))
                self.assertIsNone(setup.launcher_engine("5.9"))

    def test_startup_progress_is_scoped_fresh_and_redacted(self):
        import datetime
        import time
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / "Exhibit.uproject"
            log = project.parent / "Saved/Logs/Exhibit.log"
            log.parent.mkdir(parents=True)
            now = time.time()
            stamp = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).strftime("%Y.%m.%d-%H.%M.%S:%f")[:-3]
            log.write_text(f"[{stamp}][  0]LogStaticMesh: Display: Building static mesh private-asset-name\n")
            self.assertEqual(set(setup.editor_progress(project, now)), {"activity", "lastProgressUtc"})
            self.assertNotIn("private", str(setup.editor_progress(project, now)))
            self.assertIsNone(setup.editor_progress(project, now + 125))
            self.assertIsNone(setup.editor_progress(project.with_name("Another.uproject"), now))
            log.write_text(f"[{stamp}][  0]LogNet: Display: connection active\n")
            self.assertIsNone(setup.editor_progress(project, now))

    def test_wait_extension_requires_recent_progress_and_is_bounded(self):
        with patch.object(setup.time, "monotonic", return_value=2000), patch.object(setup, "editor_progress", return_value={"activity":"preparing Unreal assets"}):
            self.assertTrue(setup.can_wait_for_editor(None, 1900))
            self.assertFalse(setup.can_wait_for_editor(None, 1900, False))
            self.assertFalse(setup.can_wait_for_editor(None, 100))
        with patch.object(setup.time, "monotonic", return_value=2000), patch.object(setup, "editor_progress", return_value=None):
            self.assertFalse(setup.can_wait_for_editor(None, 1900))

    def fake_plugin(self, directory, name):
        descriptor = directory / name / (name + ".uplugin")
        descriptor.parent.mkdir(parents=True)
        descriptor.write_text('{"FileVersion":3, "Description":"literal ,]", "Modules": [{},],}')

    def test_create_validates_requested_plugins_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            engine = root / "EngineInstall"
            self.fake_plugin(engine / "Engine/Plugins/Editor", "ExampleTools")
            project = root / "Project/Project.uproject"
            with patch.object(setup, "resolve_engine", return_value=(engine, None, "5.8")):
                for bad in ("../outside", "Missing", "ExampleTools.uplugin"):
                    with self.subTest(name=bad), self.assertRaises(ValueError):
                        setup.create(project, ["ExampleTools", bad])
                    self.assertFalse(project.parent.exists())
                setup.create(project, ["exampletools", "ExampleTools"])
            self.assertEqual([r["Name"] for r in json.loads(project.read_bytes())["Plugins"]],
                             [*setup.PLUGINS, "ExampleTools"])

    def test_enable_plugins_preserves_metadata_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "Project/Project.uproject"
            engine = root / "EngineInstall"
            self.fake_plugin(project.parent / "Plugins", "LocalTools")
            self.fake_plugin(root / "Extra", "ExtraTools")
            other = {"Name": "Disabled", "Enabled": False, "PlatformDenyList": ["Win64"]}
            initial = {"FileVersion": 3, "AdditionalPluginDirectories": ["../Extra"], "Custom": "retained",
                       "Plugins": [{"Name": "LocalTools", "Enabled": False, "PlatformAllowList": ["Win64"]}, other]}
            project.write_text(json.dumps(initial), encoding="utf-8-sig")
            args = Namespace(action="enable-plugins", engine=None, enable_plugin=["localtools", "ExtraTools"])
            with patch.object(setup, "selected_engine", return_value=(engine, None, "5.8")), \
                    patch.object(setup, "chosen", return_value={"pid": 123}):
                before = project.read_bytes()
                with self.assertRaisesRegex(ValueError, "Close the selected editor"):
                    setup.run_project(args, project)
                self.assertEqual(project.read_bytes(), before)
            with patch.object(setup, "selected_engine", return_value=(engine, None, "5.8")), \
                    patch.object(setup, "chosen", return_value=None):
                self.assertEqual(setup.run_project(args, project)["changed"], ["LocalTools", "ExtraTools"])
                after = project.read_bytes()
                self.assertTrue(after.startswith(b"\xef\xbb\xbf"))
                initial["Plugins"][0]["Enabled"] = True
                initial["Plugins"].append({"Name": "ExtraTools", "Enabled": True})
                self.assertEqual(json.loads(after), initial)
                with patch.object(setup, "write_descriptor", side_effect=AssertionError("unexpected write")):
                    self.assertEqual(setup.run_project(args, project)["changed"], [])
                self.assertEqual(project.read_bytes(), after)
                args.enable_plugin = ["../bad"]
                with self.assertRaises(ValueError):
                    setup.run_project(args, project)
                self.assertEqual(project.read_bytes(), after)

    def test_descriptor_publish_preserves_concurrent_edits_and_cleans_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Project.uproject")
            project.write_bytes(b'{"Custom":1}')
            with self.assertRaisesRegex(ValueError, "changed during setup"):
                setup.write_descriptor(project, {}, before=b"{}")
            with self.assertRaises(FileExistsError):
                setup.write_descriptor(project, {})
            self.assertEqual(project.read_bytes(), b'{"Custom":1}')
            self.assertEqual(list(project.parent.iterdir()), [project])

    def test_create_preserves_existing_project(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide/Guide.uproject")
            setup.create(project)
            before = project.read_bytes()
            desc = json.loads(before)
            self.assertEqual(desc["EngineAssociation"], "5.8")
            self.assertEqual([p["Name"] for p in desc["Plugins"]], list(setup.PLUGINS))
            with self.assertRaises(ValueError):
                setup.create(project)
            self.assertEqual(project.read_bytes(), before)

    def test_create_select_and_install_are_engine_specific(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            engine = root / "CustomEngine"
            build = engine / "Engine/Build/Build.version"
            exe = engine / "Engine/Binaries/Win64/UnrealEditor.exe"
            build.parent.mkdir(parents=True)
            exe.parent.mkdir(parents=True)
            build.write_text('{"MajorVersion":5,"MinorVersion":9,"PatchVersion":1}')
            exe.touch()
            project = root / "Game/Game.uproject"
            setup.create(project, engine_override=engine)
            self.assertEqual(json.loads(project.read_bytes())["EngineAssociation"], "5.9")
            self.assertEqual(setup.selected_engine(project, engine), (engine, exe, "5.9"))
            self.assertEqual(setup.resolve_engine("{custom-build}", engine), (engine, exe, "5.9"))
            with self.assertRaisesRegex(ValueError, "targets UE 5.8"):
                setup.create(root / "Other/Other.uproject", engine_override=engine, engine_version="5.8")
            with self.assertRaisesRegex(ValueError, "Preserve"):
                setup.resolve_engine("5.7", engine)
            args = Namespace(action="install-sdk", engine=engine, cloud_avatars=False, require_release=False, archive=None)
            with patch.object(setup, "chosen", return_value=None), patch.object(setup.urllib.request, "urlopen") as download:
                with self.assertRaisesRegex(ValueError, "No verified public SDK archive"):
                    setup.run_project(args, project)
                download.assert_not_called()
                self.assertFalse((project.parent / "Plugins").exists())
                sdk = project.parent / "Plugins/ConvAI"
                skill = sdk / "Content/Skills/ConvaiQuickStart.uasset"
                skill.parent.mkdir(parents=True)
                skill.touch()
                args.action = "status"
                descriptor = sdk / "ConvAI.uplugin"
                descriptor.write_text('{"EngineVersion":"5.8.0"}')
                self.assertFalse(setup.run_project(args, project)["compatible"])
                descriptor.write_text('{"EngineVersion":"5.9.0"}')
                status = setup.run_project(args, project)
                self.assertTrue(status["compatible"])
                self.assertIsNone(status["supportedRelease"])
                self.assertEqual(status["engineVersion"], "5.9")

    def test_unknown_editor_blocks_second_launch(self):
        with patch.object(setup, "editors", return_value=[{"pid": 10, "project": None}]):
            with self.assertRaisesRegex(ValueError, "unresolved"):
                setup.chosen(Path("Guide.uproject"))

    def test_busy_editor_keeps_its_owned_port(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            sdk_dir = project.parent / "Plugins/ConvAI"
            skill = sdk_dir / "Content/Skills/ConvaiQuickStart.uasset"
            skill.parent.mkdir(parents=True)
            skill.touch()
            (sdk_dir / "ConvAI.uplugin").write_text("{}")
            args = Namespace(action="connect", engine=None, cloud_avatars=False, require_release=False)
            with patch.object(setup, "selected_engine", return_value=(Path(temp), None, "5.8")), \
                    patch.object(setup, "chosen", return_value={"pid": 20, "launchPort": 2345}), \
                    patch.object(setup, "addresses", return_value={2345}), \
                    patch.object(setup, "Mcp", side_effect=TimeoutError), \
                    patch.object(setup, "free_port", side_effect=AssertionError):
                with self.assertRaisesRegex(ValueError, "already owns port 2345"):
                    setup.run_project(args, project)

    def test_selected_editor_modal_is_reported_before_reconnect(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            sdk_dir = project.parent / "Plugins/ConvAI"
            skill = sdk_dir / "Content/Skills/ConvaiQuickStart.uasset"
            skill.parent.mkdir(parents=True)
            skill.touch()
            (sdk_dir / "ConvAI.uplugin").write_text("{}")
            args = Namespace(action="status", engine=None, cloud_avatars=False, require_release=False)
            decision = "Ask the user to choose Yes or No, or leave the dialog open."
            with patch.object(setup, "selected_engine", return_value=(Path(temp), None, "5.8")), \
                    patch.object(setup, "chosen", return_value={"pid": 77}), \
                    patch.object(setup, "pending_editor_decision", return_value=decision) as modal, \
                    patch.object(setup, "Mcp") as client, patch.object(setup.subprocess, "Popen") as launch:
                self.assertEqual(setup.run_project(args, project)["waitingForUser"], decision)
                for args.action in ("connect", "skills", "setup-codex", "call"):
                    with self.assertRaisesRegex(ValueError, "Ask the user"):
                        setup.run_project(args, project)
                modal.assert_called_with(77, project)
                client.assert_not_called()
                launch.assert_not_called()
                modal.return_value = None
                args.action = "status"
                self.assertNotIn("waitingForUser", setup.run_project(args, project))

    def test_one_time_decline_requires_project_process_and_current_token(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            token = "ab" * 16
            folder = setup.prompt_directory(project)
            folder.mkdir(parents=True)
            pending = folder / f"77-{token}.pending"
            request = pending.with_suffix(".decline")
            ack = pending.with_suffix(".declined")
            with patch.object(setup, "chosen", return_value={"pid": 77}):
                other = folder / f"78-{token}.pending"
                other.write_text(str(project))
                pending.write_text(str(project.with_name("Other.uproject")))
                self.assertIsNone(setup.animation_repair_prompt(project, 77))
                with self.assertRaisesRegex(ValueError, "no longer pending"):
                    setup.decline_animation_repair(project, token)
                self.assertFalse(request.exists())
                pending.write_text(str(project), encoding="utf-8-sig")
                self.assertEqual(setup.animation_repair_prompt(project, 77), token)
                with self.assertRaisesRegex(ValueError, "no longer pending"):
                    setup.decline_animation_repair(project, "cd" * 16)
                self.assertTrue(pending.is_file())

                def editor_declines(_):
                    self.assertEqual(request.read_text(encoding="utf-8-sig"), str(project))
                    request.rename(ack)

                with patch.object(setup.time, "sleep", side_effect=editor_declines):
                    result = setup.decline_animation_repair(project, token)
                self.assertEqual(result["result"], "declined")
                self.assertFalse(pending.exists())
                self.assertTrue(other.is_file())

    def test_missing_ack_never_reports_a_successful_decline(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            folder = setup.prompt_directory(project)
            folder.mkdir(parents=True)
            token = "ab" * 16
            (folder / f"77-{token}.pending").write_text(str(project))
            with patch.object(setup, "chosen", return_value={"pid": 77}), \
                    patch.object(setup.time, "monotonic", side_effect=[0, 15]):
                with self.assertRaisesRegex(ValueError, "has not acknowledged"):
                    setup.decline_animation_repair(project, token)

    def test_yes_requires_a_capability_from_the_selected_project(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            folder = setup.prompt_directory(project)
            folder.mkdir(parents=True)
            token = "ef" * 16
            pending = folder / f"77-{token}.pending"
            pending.write_text(str(project))
            with patch.object(setup, "chosen", return_value={"pid": 77}):
                for owner in (None, project.with_name("Other.uproject")):
                    if owner:
                        pending.with_suffix(".can-accept").write_text(str(owner))
                    with self.assertRaisesRegex(ValueError, "native dialog"):
                        setup.answer_animation_repair(project, token, "yes")
                    self.assertTrue(pending.exists())

    def test_yes_tracks_native_saves_and_partial_failures(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            folder = setup.prompt_directory(project)
            folder.mkdir(parents=True)
            with patch.object(setup, "chosen", return_value={"pid": 77}):
                for failed in (0, 1):
                    token = str(failed) * 32
                    base = folder / f"77-{token}"
                    base.with_suffix(".pending").write_text(str(project))
                    base.with_suffix(".can-accept").write_text(str(project))
                    def begin_repair(_):
                        base.with_suffix(".accept").rename(base.with_suffix(".repairing"))

                    with patch.object(setup.time, "sleep", side_effect=begin_repair), \
                            patch.object(setup.time, "monotonic", side_effect=[0, 1, 15]):
                        result = setup.answer_animation_repair(project, token, "yes")
                    self.assertEqual(result["result"], "repairing")
                    counts = {"fixed": 2, "failed": failed, "checked": 3}
                    base.with_suffix(".repaired").write_text(json.dumps(counts))
                    base.with_suffix(".repairing").unlink()
                    result = setup.answer_animation_repair(project, token, "yes")
                    self.assertEqual(result["result"], "partial" if failed else "repaired")
                    self.assertEqual(result["fixed"], 2)
                    self.assertEqual(result["failed"], failed)

    def test_reuses_native_project_endpoint_and_requires_selected_pid_ownership(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "Project.uproject"
            config = root / ".codex/config.toml"
            config.parent.mkdir()
            config.write_text('[mcp_servers.unreal-mcp]\nurl = "http://127.0.0.1:9001/editor"\n')
            sdk = root / "Plugins/ConvAI"
            skill = sdk / "Content/Skills/ConvaiQuickStart.uasset"
            skill.parent.mkdir(parents=True)
            skill.touch()
            (sdk / "ConvAI.uplugin").write_text("{}")
            args = Namespace(action="connect", engine=None, cloud_avatars=False, require_release=False)
            with patch.object(setup, "selected_engine", return_value=(root, root / "UnrealEditor.exe", "5.8")), \
                    patch.object(setup, "chosen") as chosen, patch.object(setup, "addresses") as addresses, \
                    patch.object(setup, "Mcp") as client, patch.object(setup.subprocess, "Popen") as launch, \
                    patch.object(setup, "free_port", side_effect=AssertionError):
                chosen.return_value = {"pid": 42, "launchPort": 9999}
                addresses.return_value = {9999}
                with self.assertRaisesRegex(ValueError, "configured port 9001"):
                    setup.run_project(args, project)
                addresses.assert_called_once_with(42)
                client.assert_not_called()
                launch.assert_not_called()
                chosen.return_value = None
                launch.return_value.pid = 43
                launch.return_value.poll.return_value = None
                addresses.return_value = {9001}
                client.return_value.agent_skills.side_effect = lambda paths=(): (
                    {setup.SKILL: {"instructions": "Ready"}} if paths else {setup.SKILL: "QuickStart"})
                result = setup.run_project(args, project)
                self.assertEqual((result["port"], result["path"], result["pid"]), (9001, "/editor", 43))
                addresses.assert_called_with(43)
                client.assert_called_once_with(9001, "/editor")
                launch.assert_called_once_with([str(root / "UnrealEditor.exe"), str(project),
                                                "-ModelContextProtocolStartServer", "-ModelContextProtocolPort=9001"], cwd=root)

    def test_codex_endpoint_accepts_only_project_loopback_transport(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            config = project.parent / ".codex/config.toml"
            config.parent.mkdir()
            config.write_text('[mcp_servers.other]\nurl = "https://example.invalid"\n')
            self.assertIsNone(setup.codex_endpoint(project))
            for url in ("http://example.invalid:8000/mcp", "http://127.0.0.1:65536/mcp",
                        "http://127.0.0.1:8000/mcp?token=private"):
                config.write_text('[mcp_servers.unreal-mcp]\nurl = ' + json.dumps(url))
                with self.subTest(url=url), self.assertRaisesRegex(ValueError, "loopback"):
                    setup.codex_endpoint(project)

    def test_occupied_managed_port_requests_native_migration_and_preserves_fixed_ports(self):
        with tempfile.TemporaryDirectory() as temp, socket.socket() as foreign:
            root = Path(temp).resolve()
            project = root / "Demo.uproject"
            sdk = root / "Plugins/ConvAI"
            skill = sdk / "Content/Skills/ConvaiQuickStart.uasset"
            skill.parent.mkdir(parents=True)
            skill.touch()
            (sdk / "ConvAI.uplugin").write_text("{}")
            header = sdk / "Source/ConvaiEditor/Public/Services/Mcp/ConvaiMcpSetup.h"
            header.parent.mkdir(parents=True)
            header.write_text("ApplyRequestedCodexTransport( ConvaiSetupMoveFromPort")
            foreign.bind((setup.LOOPBACK, 0))
            foreign.listen(1)
            foreign.setblocking(False)
            old_port = foreign.getsockname()[1]
            config = root / ".codex/config.toml"
            config.parent.mkdir()
            original = f'[mcp_servers.unreal-mcp]\nurl = "http://127.0.0.1:{old_port}/editor"\n'
            config.write_text(original)
            args = Namespace(action="connect", engine=None, cloud_avatars=False, require_release=False, port=None)
            with patch.object(setup, "selected_engine", return_value=(root, root / "UnrealEditor.exe", "5.8")), \
                    patch.object(setup, "chosen", return_value=None), patch.object(setup.subprocess, "Popen") as launch, \
                    patch.object(setup, "wait_native_setup", side_effect=ValueError("replacement became occupied")), \
                    patch.object(setup, "Mcp", side_effect=AssertionError("foreign listener contacted")):
                with self.assertRaisesRegex(ValueError, "externally managed"):
                    setup.run_project(args, project)
                settings = root / "Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini"
                settings.parent.mkdir(parents=True)
                settings.write_text(f"[ConvaiMcpTransport]\nAutomaticPort={old_port}\n")
                args.port = old_port
                with self.assertRaisesRegex(ValueError, "fixed"):
                    setup.run_project(args, project)
                launch.assert_not_called()
                args.port = None
                with self.assertRaisesRegex(ValueError, "replacement became occupied"):
                    setup.run_project(args, project)
                command = launch.call_args.args[0]
                self.assertIn(f"-ConvaiSetupMoveFromPort={old_port}", command)
                chosen_port = int(next(a.split("=")[1] for a in command if a.startswith("-ModelContextProtocolPort=")))
                self.assertNotEqual(chosen_port, old_port)
                self.assertEqual(len(str(chosen_port)), len(str(old_port)))
                self.assertEqual(config.read_text(), original)
                with self.assertRaises(BlockingIOError):
                    foreign.accept()

    def test_native_setup_uses_sdk_receipt_and_verifies_live_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "Demo.uproject"
            sdk = root / "Plugins/ConvAI"
            skill = sdk / "Content/Skills/ConvaiQuickStart.uasset"
            skill.parent.mkdir(parents=True)
            skill.touch()
            (sdk / "ConvAI.uplugin").write_text("{}")
            args = Namespace(action="setup-codex", engine=None, cloud_avatars=False, require_release=False,
                             port=None, offscreen=True)
            editor = Mock(pid=51)
            editor.poll.return_value = None
            log = root / "Saved/Logs/Demo.log"
            log.parent.mkdir(parents=True)
            log.write_text("ConvaiMcp: Codex transport stale configured.\n")

            def start(argv, cwd):
                self.assertEqual(cwd, root)
                self.assertEqual(argv[1], str(project))
                if config.exists() or args.port is not None:
                    self.assertIn("-ModelContextProtocolPort=9333", argv)
                else:
                    self.assertIn("-ConvaiSetupAvailablePort=9333", argv)
                self.assertIn("-RenderOffscreen", argv)
                self.assertIn("-EnablePlugins=ConvAI,ModelContextProtocol,AllToolsets,Terminal", argv)
                request = next(a.split("=")[1] for a in argv if a.startswith("-ConvaiSetupCodexMcp="))
                config.parent.mkdir(exist_ok=True)
                config.write_text('[mcp_servers.unreal-mcp]\nurl = "http://127.0.0.1:9333/editor"\n')
                with log.open("a") as stream:
                    stream.write(f"ConvaiMcp: Codex transport {request} configured.\n")
                return editor

            config = root / ".codex/config.toml"
            with patch.object(setup, "selected_engine", return_value=(root, root / "UnrealEditor.exe", "5.8")), \
                    patch.object(setup, "chosen", return_value=None) as chosen, \
                    patch.object(setup, "addresses", return_value={9333}) as owned, \
                    patch.object(setup, "free_port", return_value=9333) as free, \
                    patch.object(setup.subprocess, "Popen", side_effect=start) as launch, patch.object(setup, "Mcp") as mcp:
                with self.assertRaisesRegex(ValueError, "Set Up AI Coding"):
                    setup.run_project(args, project)
                header = sdk / "Source/ConvaiEditor/Public/Services/Mcp/ConvaiMcpSetup.h"
                header.parent.mkdir(parents=True)
                header.write_text("static void ApplyRequestedCodexTransport();")
                chosen.return_value = {"pid": 50}
                with self.assertRaisesRegex(ValueError, "already open"):
                    setup.run_project(args, project)
                launch.assert_not_called()
                chosen.return_value = None
                args.port = 9333
                with patch.object(setup, "port_available", return_value=False), self.assertRaisesRegex(ValueError, "fixed MCP port"):
                    setup.run_project(args, project)
                launch.assert_not_called()
                args.port = None
                mcp.return_value.agent_skills.side_effect = lambda paths=(): (
                    {setup.SKILL: {"instructions": "Verified"}} if paths else {setup.SKILL: "QuickStart"})
                args.action = "connect"  # A new capable project takes the same native route automatically.
                self.assertEqual(setup.run_project(args, project), {
                    "project": str(project), "port": 9333, "path": "/editor", "pid": 51, "instructions": "Verified",
                    "availableSkills": {setup.SKILL: "QuickStart"}})
                launch.assert_called_once()
                owned.assert_called_once_with(51)
                mcp.assert_called_once_with(9333, "/editor")
                args.action = "setup-codex"
                self.assertEqual(setup.run_project(args, project)["port"], 9333)
                args.port = 9333
                self.assertEqual(setup.run_project(args, project)["port"], 9333)
                args.port = 9555
                with self.assertRaisesRegex(ValueError, "differs"):
                    setup.run_project(args, project)
                free.assert_called_once()
                with log.open("a") as stream:
                    stream.write("ConvaiMcp: Codex transport current failed: Config could not be verified.\n")
                with self.assertRaisesRegex(ValueError, "Config could not be verified"):
                    setup.wait_native_setup(project, editor, "current", setup.time.monotonic() + 1)

    def test_reads_registered_skill_catalog_and_details_in_both_tool_modes(self):
        path = "/Game/Skills/ProjectGuide.ProjectGuide_C"
        catalog = {path: "Guide for this project"}
        details = {path: {"instructions": "Use the project's registered workflow."}}
        for names in (["call_tool"], ["ToolsetRegistry_AgentSkillToolset_ListSkills",
                                     "ToolsetRegistry_AgentSkillToolset_GetSkills"]):
            with self.subTest(names=names):
                client = object.__new__(setup.Mcp)
                client.rpc = Mock(return_value={"tools": [{"name": name} for name in names]})
                client.tool = Mock(side_effect=[[{"type": "text", "text": json.dumps({"returnValue": values})}]
                                               for values in (catalog, details, {})])
                self.assertEqual(client.agent_skills(), catalog)
                self.assertEqual(client.agent_skills([path]), details)
                with self.assertRaisesRegex(ValueError, "No live instructions"):
                    client.agent_skills(["/Game/Removed"])
                calls = client.tool.call_args_list
                if names == ["call_tool"]:
                    self.assertEqual(calls[0].args[1]["tool_name"], "ListSkills")
                    self.assertEqual(calls[1].args[1], {"toolset_name": "ToolsetRegistry.AgentSkillToolset",
                                                       "tool_name": "GetSkills", "arguments": {"skillPaths": [path]}})
                else:
                    self.assertEqual(calls[0].args, (names[0], {}))
                    self.assertEqual(calls[1].args, (names[1], {"skillPaths": [path]}))
                client.rpc.assert_called_once_with("tools/list", {})

    def test_viewport_capture_passes_native_optional_arguments_as_null(self):
        viewport_spec = importlib.util.spec_from_file_location("viewport", SCRIPT.with_name("viewport.py"))
        viewport = importlib.util.module_from_spec(viewport_spec)
        with patch.object(sys, "dont_write_bytecode", True):
            viewport_spec.loader.exec_module(viewport)
        data = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jCxkAAAAASUVORK5CYII="
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Demo.uproject")
            project.touch()
            output = project.with_suffix(".png")
            with patch.object(viewport.sys, "argv", ["viewport.py", str(project), str(output)]), \
                    patch.object(viewport.subprocess, "run") as run, patch("builtins.print"):
                run.return_value.stdout = json.dumps([{"type": "image", "data": data}])
                viewport.main()
                request = json.loads(run.call_args.kwargs["input"])
                self.assertEqual(request["arguments"], {"captureTransform": None, "annotations": None, "bShowUI": False})
                self.assertEqual(output.read_bytes(), base64.b64decode(data))

    def test_requested_release_selects_project_override_for_older_engine_sdk(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Project", "Project.uproject")
            engine = Path(temp, "UE")
            sdk = engine / "Engine/Plugins/Marketplace/ConvAI"
            skill = sdk / "Content/Skills/ConvaiQuickStart.uasset"
            skill.parent.mkdir(parents=True)
            skill.touch()
            (sdk / "ConvAI.uplugin").write_text(json.dumps({"VersionName": "older"}))
            args = Namespace(action="status", engine=None, cloud_avatars=False, require_release=False, archive=None)
            with patch.object(setup, "selected_engine", return_value=(engine, None, "5.8")), \
                    patch.object(setup, "chosen", return_value=None), patch.object(setup, "install") as install:
                self.assertTrue(setup.run_project(args, project)["compatible"])
                args.action = "install-sdk"
                self.assertEqual(setup.run_project(args, project)["reused"], str(sdk))
                install.assert_not_called()
                args.require_release = True
                args.action = "status"
                status = setup.run_project(args, project)
                self.assertEqual(status["sdkVersion"], "older")
                self.assertEqual(status["supportedRelease"], setup.SDK_RELEASE)
                self.assertFalse(status["compatible"])
                args.action = "connect"
                with self.assertRaisesRegex(ValueError, "older"):
                    setup.run_project(args, project)
                args.action = "install-sdk"
                setup.run_project(args, project)
                install.assert_called_once_with(project, "5.8", None)
                (sdk / "ConvAI.uplugin").write_text(json.dumps({"VersionName": setup.SDK_RELEASE}))
                self.assertEqual(setup.run_project(args, project)["reused"], str(sdk))

    def test_wrong_release_in_existing_project_requires_upgrade_choice(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Project.uproject")
            sdk = project.parent / "Plugins/ConvAI"
            sdk.mkdir(parents=True)
            (sdk / "ConvAI.uplugin").write_text(json.dumps({"VersionName": "older"}))
            args = Namespace(action="install-sdk", engine=None, cloud_avatars=False, require_release=True, archive=None)
            with patch.object(setup, "selected_engine", return_value=(Path(temp), None, "5.8")), \
                    patch.object(setup, "chosen", return_value=None), patch.object(setup, "install") as install:
                with self.assertRaisesRegex(ValueError, "existing project SDK"):
                    setup.run_project(args, project)
                install.assert_not_called()

    def test_verified_archive_installs_only_selected_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Guide.uproject")
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as package:
                package.writestr("V5.8/Convai/ConvAI.uplugin", "{}")
                package.writestr("V5.8/Convai/Content/Skills/ConvaiQuickStart.uasset", "skill")
                package.writestr("README.txt", "outside plugin")
            archive = data.getvalue()
            with patch.object(setup.urllib.request, "urlopen", return_value=io.BytesIO(archive)):
                with self.assertRaisesRegex(ValueError, "digest"):
                    setup.install(project, "5.8")
            self.assertEqual(list((project.parent / "Plugins").iterdir()), [])
            with patch.object(setup.urllib.request, "urlopen", return_value=io.BytesIO(archive)), \
                    patch.object(setup, "DIGEST", hashlib.sha256(archive).hexdigest()):
                dest = Path(setup.install(project, "5.8")["installed"])
            self.assertTrue((dest / "Content/Skills/ConvaiQuickStart.uasset").is_file())
            self.assertEqual(list(dest.rglob("README.txt")), [])

            cached = Path(temp, setup.ASSET)
            cached.write_bytes(archive)
            second = Path(temp, "Second/Second.uproject")
            setup.create(second)
            with patch.object(setup.urllib.request, "urlopen", side_effect=AssertionError("unexpected download")):
                with self.assertRaisesRegex(ValueError, "digest"):
                    setup.install(second, "5.8", cached)
                self.assertEqual(list((second.parent / "Plugins").iterdir()), [])
                with patch.object(setup, "DIGEST", hashlib.sha256(archive).hexdigest()):
                    local_dest = Path(setup.install(second, "5.8", cached)["installed"])
            self.assertEqual((local_dest / "ConvAI.uplugin").read_bytes(), (dest / "ConvAI.uplugin").read_bytes())
            self.assertEqual(cached.read_bytes(), archive)
