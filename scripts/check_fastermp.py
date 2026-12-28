#!/usr/bin/env python3
"""Static checks for a FasterMP Windows client package.

This does not load the DLLs, start a game, or prove Florida Driving Sim
compatibility. It only checks that a folder is a complete x86-64 FasterMP
manual-install set and whether those files match a published release.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import urllib.request
from pathlib import Path

OFFICIAL_SUMS_URL = "https://fastermp.app/downloads/SHA256SUMS.txt"
OFFICIAL_UPDATE_URL = "https://fastermp.app/downloads/update.json"
REQUIRED_DLLS = {
    "sixm.dll": "larp_mod_main",
    "sixm_host.dll": "larp_mod_main",
}
HOST_EXPORTS = {
    "larp_mod_main",
    "sixm_host_abi_version",
    "sixm_host_api_size",
}
CLIENT_EXPORTS = {
    "larp_mod_main",
    "larp_mod_can_unload",
}
MACHINE_AMD64 = 0x8664
MAGIC_PE32_PLUS = 0x20B


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_pe64_dll(data: bytes) -> None:
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("Missing DOS header")
    offset = struct.unpack_from("<I", data, 0x3C)[0]
    if offset + 26 > len(data) or data[offset:offset + 4] != b"PE\0\0":
        raise ValueError("Missing PE header")
    if struct.unpack_from("<H", data, offset + 4)[0] != MACHINE_AMD64:
        raise ValueError("DLL is not x86-64")
    if not struct.unpack_from("<H", data, offset + 22)[0] & 0x2000:
        raise ValueError("PE image is not a DLL")
    if struct.unpack_from("<H", data, offset + 24)[0] != MAGIC_PE32_PLUS:
        raise ValueError("DLL is not PE32+")


def parse_sums(text: str) -> dict[str, str]:
    sums = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        digest, name = line.split(maxsplit=1)
        sums[name.lstrip("*")] = digest.lower()
    return sums


def fetch_text(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def named_exports(path: Path) -> set[str]:
    dump = subprocess.check_output(
        ["x86_64-w64-mingw32-objdump", "-p", str(path)],
        text=True,
        stderr=subprocess.STDOUT,
    )
    marker = "[Ordinal/Name Pointer] Table"
    if marker not in dump:
        raise ValueError(f"{path.name}: no named export table")
    table = dump.split(marker, 1)[1].split("\n\n", 1)[0]
    names = set()
    for line in table.splitlines():
        parts = line.split()
        if parts and parts[0].startswith("["):
            names.add(parts[-1])
    return names


def inspect_host_source(path: Path) -> list[str]:
    notes = []
    payload = json.loads(path.read_text())
    source_ref = str(payload.get("source_ref", ""))
    source_url = str(payload.get("source_url", payload.get("source_path", "")))
    asset_url = str(payload.get("asset_url", ""))
    if source_ref.startswith("p11.") or "github.com/traidy2222/FasterMP" in source_url:
        notes.append(
            f"{path.name} still pins GitHub {source_ref or source_url}; "
            "current FasterMP packages pin fastermp.app and include the host SHA-256"
        )
    if "fastermp.app/downloads/sixm_host.dll" in asset_url and "sha256" not in payload:
        notes.append(f"{path.name} is missing the host SHA-256 field")
    return notes


def check_package(
    folder: Path,
    expected: dict[str, str] | None = None,
    require_current: bool = False,
) -> dict[str, object]:
    folder = folder.resolve()
    missing = [name for name in REQUIRED_DLLS if not (folder / name).is_file()]
    if missing:
        raise ValueError(f"{folder}: missing {', '.join(missing)}")

    report: dict[str, object] = {"folder": str(folder), "files": {}, "notes": []}
    notes: list[str] = report["notes"]  # type: ignore[assignment]
    files: dict[str, dict[str, str]] = report["files"]  # type: ignore[assignment]

    for name, required_export in REQUIRED_DLLS.items():
        path = folder / name
        data = path.read_bytes()
        check_pe64_dll(data)
        digest = hashlib.sha256(data).hexdigest()
        exports = named_exports(path)
        needed = HOST_EXPORTS if name == "sixm_host.dll" else CLIENT_EXPORTS
        absent = sorted(needed - exports)
        if absent:
            raise ValueError(f"{name}: missing exports {', '.join(absent)}")
        if required_export not in exports:
            raise ValueError(f"{name}: missing {required_export}")
        files[name] = {"sha256": digest, "size": str(len(data))}
        if expected and name in expected and digest != expected[name]:
            message = (
                f"{name} hash {digest} does not match expected {expected[name]}"
            )
            if require_current:
                raise ValueError(message)
            notes.append(message)

    host_source = folder / "host-source.json"
    if host_source.is_file():
        notes.extend(inspect_host_source(host_source))
    else:
        notes.append("host-source.json is missing")

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder containing sixm.dll and sixm_host.dll")
    parser.add_argument(
        "--sums",
        type=Path,
        help="Local SHA256SUMS.txt to compare against",
    )
    parser.add_argument(
        "--fetch-official",
        action="store_true",
        help=f"Download {OFFICIAL_SUMS_URL} and require a match",
    )
    parser.add_argument(
        "--require-current",
        action="store_true",
        help="Fail when DLL hashes do not match the selected sums",
    )
    args = parser.parse_args(argv)

    expected = None
    require_current = args.require_current
    if args.fetch_official:
        expected = parse_sums(fetch_text(OFFICIAL_SUMS_URL))
        update = json.loads(fetch_text(OFFICIAL_UPDATE_URL))
        print(f"official FasterMP build {update.get('build')}")
        require_current = True
    elif args.sums:
        expected = parse_sums(args.sums.read_text())

    report = check_package(args.folder, expected=expected, require_current=require_current)
    for name, info in report["files"].items():  # type: ignore[union-attr]
        print(f"{name}: sha256={info['sha256']} size={info['size']} x86-64 PE32+ DLL")
    notes = report["notes"]
    if notes:
        print("notes:")
        for note in notes:  # type: ignore[union-attr]
            print(f"  - {note}")
        if require_current:
            return 1
    else:
        print("package matches the selected FasterMP hashes")
    print(
        "Static checks only: this does not load FasterMP, Florida Driving Sim, "
        "or a GTA title."
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
