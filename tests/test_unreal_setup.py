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
            args = Namespace(action="connect", engine=None, cloud_avatars=False)
            with patch.object(setup, "selected_engine", return_value=(Path(temp), None)), \
                    patch.object(setup, "chosen", return_value={"pid": 20, "launchPort": 2345}), \
                    patch.object(setup, "addresses", return_value={2345}), \
                    patch.object(setup, "Mcp", side_effect=TimeoutError), \
                    patch.object(setup, "free_port", side_effect=AssertionError):
                with self.assertRaisesRegex(ValueError, "already owns port 2345"):
                    setup.run_project(args, project)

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
