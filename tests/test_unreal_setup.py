import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from argparse import Namespace
from unittest.mock import patch
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / "shared/skills/convai-unreal-setup/scripts/unreal.py"
spec = importlib.util.spec_from_file_location("unreal_setup", SCRIPT)
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class UnrealSetupTests(unittest.TestCase):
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
            with patch.object(setup, "resolve_engine", return_value=(engine, None)):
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
            with patch.object(setup, "selected_engine", return_value=(engine, None)), \
                    patch.object(setup, "chosen", return_value={"pid": 123}):
                before = project.read_bytes()
                with self.assertRaisesRegex(ValueError, "Close the selected editor"):
                    setup.run_project(args, project)
                self.assertEqual(project.read_bytes(), before)
            with patch.object(setup, "selected_engine", return_value=(engine, None)), \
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
            with patch.object(setup, "selected_engine", return_value=(Path(temp), None)), \
                    patch.object(setup, "chosen", return_value={"pid": 20, "launchPort": 2345}), \
                    patch.object(setup, "addresses", return_value={2345}), \
                    patch.object(setup, "Mcp", side_effect=TimeoutError), \
                    patch.object(setup, "free_port", side_effect=AssertionError):
                with self.assertRaisesRegex(ValueError, "already owns port 2345"):
                    setup.run_project(args, project)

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
            with patch.object(setup, "selected_engine", return_value=(engine, None)), \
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
                install.assert_called_once_with(project, None)
                (sdk / "ConvAI.uplugin").write_text(json.dumps({"VersionName": setup.SDK_RELEASE}))
                self.assertEqual(setup.run_project(args, project)["reused"], str(sdk))

    def test_wrong_release_in_existing_project_requires_upgrade_choice(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "Project.uproject")
            sdk = project.parent / "Plugins/ConvAI"
            sdk.mkdir(parents=True)
            (sdk / "ConvAI.uplugin").write_text(json.dumps({"VersionName": "older"}))
            args = Namespace(action="install-sdk", engine=None, cloud_avatars=False, require_release=True, archive=None)
            with patch.object(setup, "selected_engine", return_value=(Path(temp), None)), \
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
                    setup.install(project)
            self.assertEqual(list((project.parent / "Plugins").iterdir()), [])
            with patch.object(setup.urllib.request, "urlopen", return_value=io.BytesIO(archive)), \
                    patch.object(setup, "DIGEST", hashlib.sha256(archive).hexdigest()):
                dest = Path(setup.install(project)["installed"])
            self.assertTrue((dest / "Content/Skills/ConvaiQuickStart.uasset").is_file())
            self.assertEqual(list(dest.rglob("README.txt")), [])

            cached = Path(temp, setup.ASSET)
            cached.write_bytes(archive)
            second = Path(temp, "Second/Second.uproject")
            setup.create(second)
            with patch.object(setup.urllib.request, "urlopen", side_effect=AssertionError("unexpected download")):
                with self.assertRaisesRegex(ValueError, "digest"):
                    setup.install(second, cached)
                self.assertEqual(list((second.parent / "Plugins").iterdir()), [])
                with patch.object(setup, "DIGEST", hashlib.sha256(archive).hexdigest()):
                    local_dest = Path(setup.install(second, cached)["installed"])
            self.assertEqual((local_dest / "ConvAI.uplugin").read_bytes(), (dest / "ConvAI.uplugin").read_bytes())
            self.assertEqual(cached.read_bytes(), archive)
