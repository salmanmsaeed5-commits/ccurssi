import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_fastermp as checker


def pe64_dll():
    data = bytearray(128)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 64)
    data[64:68] = b"PE\0\0"
    struct.pack_into("<H", data, 68, checker.MACHINE_AMD64)
    struct.pack_into("<H", data, 86, 0x2000)
    struct.pack_into("<H", data, 88, checker.MAGIC_PE32_PLUS)
    return bytes(data)


def export_dump(names):
    lines = [
        "The Export Tables",
        "[Ordinal/Name Pointer] Table -- Ordinal Base 1",
    ]
    for index, name in enumerate(names):
        lines.append(f"\t[ {index}] +base[ {index + 1}] 0000 {name}")
    lines.append("")
    return "\n".join(lines)


class FasterMPCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.host = pe64_dll() + b"host"
        self.client = pe64_dll() + b"client"
        (self.folder / "sixm_host.dll").write_bytes(self.host)
        (self.folder / "sixm.dll").write_bytes(self.client)
        (self.folder / "host-source.json").write_text(
            json.dumps(
                {
                    "source_ref": "9f36847b",
                    "source_path": "mods/sixm-host",
                    "asset_url": "https://fastermp.app/downloads/sixm_host.dll",
                    "sha256": hashlib.sha256(self.host).hexdigest(),
                }
            )
        )

    def dump(self, args, **kwargs):
        name = Path(args[-1]).name
        if name == "sixm_host.dll":
            return export_dump(sorted(checker.HOST_EXPORTS))
        return export_dump(sorted(checker.CLIENT_EXPORTS))

    def test_complete_package(self):
        expected = {
            "sixm.dll": hashlib.sha256(self.client).hexdigest(),
            "sixm_host.dll": hashlib.sha256(self.host).hexdigest(),
        }
        with patch.object(checker.subprocess, "check_output", side_effect=self.dump):
            report = checker.check_package(
                self.folder, expected=expected, require_current=True
            )
        self.assertEqual(report["notes"], [])

    def test_hash_mismatch_is_reported(self):
        expected = {
            "sixm.dll": "0" * 64,
            "sixm_host.dll": hashlib.sha256(self.host).hexdigest(),
        }
        with patch.object(checker.subprocess, "check_output", side_effect=self.dump):
            report = checker.check_package(self.folder, expected=expected)
        self.assertTrue(any("sixm.dll hash" in note for note in report["notes"]))

    def test_require_current_rejects_mismatch(self):
        expected = {
            "sixm.dll": "0" * 64,
            "sixm_host.dll": hashlib.sha256(self.host).hexdigest(),
        }
        with patch.object(checker.subprocess, "check_output", side_effect=self.dump):
            with self.assertRaises(ValueError):
                checker.check_package(
                    self.folder, expected=expected, require_current=True
                )

    def test_stale_github_host_source_is_noted(self):
        (self.folder / "host-source.json").write_text(
            json.dumps(
                {
                    "source_ref": "p11.202",
                    "source_url": "https://github.com/traidy2222/FasterMP/tree/p11.202/mods/sixm-host",
                    "asset_url": "https://github.com/traidy2222/FasterMP/releases/download/p11.202/sixm_host.dll",
                }
            )
        )
        with patch.object(checker.subprocess, "check_output", side_effect=self.dump):
            report = checker.check_package(self.folder)
        self.assertTrue(any("p11.202" in note for note in report["notes"]))

    def test_wrong_architecture(self):
        data = bytearray(self.client)
        struct.pack_into("<H", data, 68, 0xAA64)
        (self.folder / "sixm.dll").write_bytes(data)
        with patch.object(checker.subprocess, "check_output", side_effect=self.dump):
            with self.assertRaises(ValueError):
                checker.check_package(self.folder)

    def test_missing_client_export(self):
        def dump(args, **kwargs):
            name = Path(args[-1]).name
            if name == "sixm.dll":
                return export_dump(["larp_mod_main"])
            return self.dump(args, **kwargs)

        with patch.object(checker.subprocess, "check_output", side_effect=dump):
            with self.assertRaises(ValueError):
                checker.check_package(self.folder)


if __name__ == "__main__":
    unittest.main()
