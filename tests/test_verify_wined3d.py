import contextlib
import hashlib
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_wined3d as verifier


def pe_header(machine=0x14C, magic=0x10B):
    data = bytearray(128)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 64)
    data[64:68] = b"PE\0\0"
    struct.pack_into("<H", data, 68, machine)
    struct.pack_into("<H", data, 86, 0x2000)
    struct.pack_into("<H", data, 88, magic)
    return bytes(data)


def symbols(export, dependency="kernel32.dll"):
    return (
        f"DLL Name: {dependency}\n"
        "The Export Tables\n"
        "[Ordinal/Name Pointer] Table -- Ordinal Base 1\n"
        f"\t[ 0] +base[ 1] 0000 {export}\n\n"
    )


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / f"wined3d-{verifier.VERSION}-win32"
        self.folder.mkdir()
        data = pe_header()
        checksum = hashlib.sha256(data).hexdigest()
        for module in verifier.EXPORTS:
            (self.folder / f"{module}.dll").write_bytes(data)
        (self.folder / "SHA256SUMS").write_text(
            "".join(f"{checksum}  ./{name}.dll\n" for name in verifier.EXPORTS)
        )

    def dump(self, args, **kwargs):
        module = Path(args[-1]).stem
        return symbols(verifier.EXPORTS[module])

    def test_complete_set(self):
        with patch.object(verifier.subprocess, "check_output", side_effect=self.dump):
            with contextlib.redirect_stdout(io.StringIO()):
                verifier.verify(self.root, "win32")

    def test_missing_dependency_file(self):
        (self.folder / "d3dcompiler_39.dll").unlink()
        with self.assertRaisesRegex(ValueError, "missing or unexpected"):
            verifier.verify(self.root, "win32")

    def test_checksum_mismatch(self):
        path = self.folder / "wined3d.dll"
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            verifier.verify(self.root, "win32")

    def test_wrong_architecture(self):
        with self.assertRaisesRegex(ValueError, "Wrong PE architecture"):
            verifier.check_pe(pe_header(), 0x8664, 0x20B)
        verifier.check_pe(pe_header(0x8664, 0x20B), 0x8664, 0x20B)

    def test_invalid_pe(self):
        with self.assertRaisesRegex(ValueError, "Missing DOS"):
            verifier.check_pe(b"", 0x14C, 0x10B)
        data = bytearray(pe_header())
        struct.pack_into("<I", data, 0x3C, 99999)
        with self.assertRaisesRegex(ValueError, "Missing PE"):
            verifier.check_pe(data, 0x14C, 0x10B)

    def test_missing_export(self):
        with patch.object(verifier.subprocess, "check_output", return_value=symbols("wrong")):
            with self.assertRaisesRegex(ValueError, "missing export"):
                verifier.verify(self.root, "win32")

    def test_unbundled_dependency(self):
        text = symbols("wined3d_create", "libgcc_s_seh-1.dll")
        with patch.object(verifier.subprocess, "check_output", return_value=text):
            with self.assertRaisesRegex(ValueError, "unbundled non-system"):
                verifier.verify(self.root, "win32")

    def test_wine_only_import(self):
        with self.assertRaisesRegex(ValueError, "Wine-only import"):
            verifier.read_symbols("__wine_unix_call\n" + symbols("wined3d_create"))

    def test_old_objdump_exports(self):
        exports, imports = verifier.read_symbols(
            "DLL Name: KERNEL32.dll\nThe Export Tables\n"
            "[Ordinal/Name Pointer] Table\n\t[ 0] Direct3DCreate9\n\n"
        )
        self.assertEqual(exports, {"Direct3DCreate9"})
        self.assertEqual(imports, {"kernel32.dll"})


if __name__ == "__main__":
    unittest.main()
