#!/usr/bin/env python3
"""Static artifact checks; this does not prove Windows runtime compatibility."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess

VERSION = "12.0-rc3"
EXPORTS = {
    "wined3d": "wined3d_create",
    "ddraw": "DirectDrawCreate",
    "d3d8": "Direct3DCreate8",
    "d3d9": "Direct3DCreate9",
    "d3d10": "D3D10CreateDevice",
    "d3d10core": "D3D10CoreCreateDevice",
    "d3d10_1": "D3D10CreateDevice1",
    "d3d11": "D3D11CreateDevice",
    "dxgi": "CreateDXGIFactory",
    "d3dcompiler_39": "D3DCompileFromMemory",
}
ARCHS = {
    "win32": ("i686-w64-mingw32", 0x14C, 0x10B),
    "win64": ("x86_64-w64-mingw32", 0x8664, 0x20B),
}
SYSTEM_DLLS = {
    "advapi32.dll", "gdi32.dll", "kernel32.dll", "ntdll.dll",
    "opengl32.dll", "ucrtbase.dll", "user32.dll",
}


def check_pe(data, machine, magic):
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("Missing DOS header")
    offset = struct.unpack_from("<I", data, 0x3C)[0]
    if offset + 26 > len(data) or data[offset:offset + 4] != b"PE\0\0":
        raise ValueError("Missing PE header")
    if struct.unpack_from("<H", data, offset + 4)[0] != machine:
        raise ValueError("Wrong PE architecture")
    if not struct.unpack_from("<H", data, offset + 22)[0] & 0x2000:
        raise ValueError("PE image is not a DLL")
    if struct.unpack_from("<H", data, offset + 24)[0] != magic:
        raise ValueError("Wrong PE32/PE32+ format")


def read_symbols(text):
    marker = "[Ordinal/Name Pointer] Table"
    if marker not in text:
        raise ValueError("No named export table")
    table = text.split(marker, 1)[1].split("\n\n", 1)[0]
    exports = {
        line.split()[-1]
        for line in table.splitlines()
        if re.match(r"\s*\[\s*\d+\]", line)
    }
    imports = set(re.findall(r"DLL Name:\s*(\S+)", text))
    imports = {name.lower() for name in imports}
    import_table = text.split("The Export Tables", 1)[0]
    if re.search(r"\b__wine_\w+", import_table):
        raise ValueError("Direct Wine-only import found")
    return exports, imports


def verify(root, arch):
    triplet, machine, magic = ARCHS[arch]
    folder = root / f"wined3d-{VERSION}-{arch}"
    expected = dict(EXPORTS)
    if arch == "win64":
        del expected["d3d8"]
    filenames = {f"{name}.dll" for name in expected}
    if {path.name for path in folder.glob("*.dll")} != filenames:
        raise ValueError(f"{folder}: missing or unexpected DLLs")
    checksums = {}
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        name = filename.removeprefix("./")
        if name in checksums:
            raise ValueError(f"Duplicate checksum: {name}")
        checksums[name] = digest
    if set(checksums) != filenames:
        raise ValueError("Checksum manifest does not match the DLL set")
    all_imports = set()
    for name, export in expected.items():
        path = folder / f"{name}.dll"
        data = path.read_bytes()
        check_pe(data, machine, magic)
        if hashlib.sha256(data).hexdigest() != checksums[path.name]:
            raise ValueError(f"{path}: checksum mismatch")
        text = subprocess.check_output(
            [f"{triplet}-objdump", "-p", str(path)], text=True
        )
        exports, imports = read_symbols(text)
        if export not in exports:
            raise ValueError(f"{path}: missing export {export}")
        unresolved = imports - filenames - SYSTEM_DLLS
        if unresolved:
            raise ValueError(f"{path}: unbundled non-system dependencies: {sorted(unresolved)}")
        all_imports |= imports
    print(f"{arch}: {len(filenames)} DLLs passed architecture, export, import and checksum checks.")
    print(f"  Windows dependencies: {', '.join(sorted(all_imports & SYSTEM_DLLS))}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path,
        default=Path(os.environ.get("WINE_BUILD_ROOT", str(Path.home() / "wine-dirs"))),
    )
    parser.add_argument("--arch", action="append", choices=ARCHS)
    args = parser.parse_args()
    for arch in args.arch or ARCHS:
        verify(args.root.expanduser(), arch)
    print("Static checks only: no Windows/game runtime test has been performed.")


if __name__ == "__main__":
    main()
