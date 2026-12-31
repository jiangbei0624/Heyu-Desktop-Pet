"""Install fixtures only. Never fetch real dependencies in the unit suite."""
import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import setup_speech


class SpeechSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.archive = self.folder / "test.zip"
        self.output = self.folder / "speech"
        payload = b"small offline fixture"
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("speech/tokens.txt", payload)
            z.writestr("licenses/example.txt", b"not used at runtime")
        self.manifest = {
            "size": self.archive.stat().st_size,
            "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "files": {"tokens.txt": [len(payload), hashlib.sha256(payload).hexdigest()]},
        }
        override = patch.object(setup_speech, "LOCK", self.manifest)
        override.start()
        self.addCleanup(override.stop)

    def test_local_install_and_repeat_without_network(self):
        setup_speech.install(self.archive, self.output)
        self.assertTrue(setup_speech.ready(self.output))
        self.assertEqual(list(self.output.iterdir()), [self.output / "tokens.txt"])
        with patch.object(setup_speech, "download") as download:
            setup_speech.install(dest=self.output)
            download.assert_not_called()

    def test_corrupt_archive_leaves_no_partial_files(self):
        self.archive.write_bytes(bytes(self.manifest["size"]))
        with self.assertRaises(ValueError):
            setup_speech.install(self.archive, self.output)
        self.assertFalse(self.output.exists())

    def test_bad_member_digest_rejected(self):
        self.manifest["files"]["tokens.txt"][1] = "0" * 64
        with self.assertRaises(ValueError):
            setup_speech.install(self.archive, self.output)
        self.assertFalse(self.output.exists())

    def test_local_files_are_preserved(self):
        self.output.mkdir()
        local = self.output / "tokens.txt"
        local.write_bytes(b"user edit")
        with self.assertRaises(ValueError):
            setup_speech.install(self.archive, self.output)
        self.assertEqual(local.read_bytes(), b"user edit")
