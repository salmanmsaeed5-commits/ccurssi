# WineD3D baseline

Build unpatched **WineD3D for Windows** from Wine **12.0-rc3**, the newest
archive listed in [WineHQ's 12.0 source directory](https://dl.winehq.org/wine/source/12.0/)
when this recipe was created. This is a D3D/DirectDraw graphics-wrapper baseline,
not a full Wine installation, a D3D12 implementation, or a Metal renderer.

## Build on Apple-silicon macOS

Requires Xcode Command Line Tools, Homebrew, and Python 3.9 or newer:

```sh
brew install mingw-w64 bison
bash scripts/build-wined3d.sh
python3 scripts/verify_wined3d.py
python3 -m unittest discover -s tests -v
```

By default, sources, intermediate objects and output go under `~/wine-dirs`,
outside this repository. The existing `wine-source` Git clone is untouched.
Override the location with `WINE_BUILD_ROOT`; use `JOBS` to change the default
two compiler jobs. `ARCHS=win32` or `ARCHS=win64` builds only that architecture.
Pass the same root and architecture to the verifier, for example:

```sh
WINE_BUILD_ROOT="$HOME/wine-dirs" ARCHS=win64 JOBS=2 bash scripts/build-wined3d.sh
python3 scripts/verify_wined3d.py --root "$HOME/wine-dirs" --arch win64
```

The recipe checks the source archive against WineHQ's published SHA-512 digest,
builds the native Wine tools, then cross-compiles only the selected graphics
DLLs and their build dependencies. It does not install Wine or change a prefix.
It verifies the digest, not the OpenPGP signature.

Outputs:

- `~/wine-dirs/wined3d-12.0-rc3-win32/`: 10 DLLs, including D3D8.
- `~/wine-dirs/wined3d-12.0-rc3-win64/`: 9 DLLs. Upstream restricts D3D8 to i386.
- Each directory includes `README.txt`, `COPYING.LIB`, `TOOLCHAIN.txt` and
  `SHA256SUMS`.

Both sets include `d3dcompiler_39.dll`, required by the D3D10 wrapper. Windows
system libraries, including the Universal C Runtime, remain prerequisites.
Use DLLs matching the **application's** architecture, not just Windows'
architecture. Keep them app-local; do not overwrite Windows system DLLs.

The standalone Windows flags must be passed through **CROSSCFLAGS** as well as
CFLAGS with this Wine version. Otherwise the PE compilation can silently omit
`USE_WIN32_OPENGL` and `USE_WIN32_VULKAN`. Native tools use Apple's compiler;
Windows DLLs use MinGW. No Wine source patches or staging patches are applied.

## What validation proves

The verifier checks the exact DLL set, PE architecture and DLL headers, key
exports, SHA-256 manifests, and static dependencies. It rejects direct
Wine-only imports and unbundled non-system DLLs. Unit tests cover rejection
of incomplete, corrupted and incorrectly targeted artifacts.

These are **static checks**, not Windows/game runtime tests. Dynamic loading,
driver behavior, rendering correctness, performance and game compatibility
still need runtime testing. This baseline does not claim compatibility with
Florida Driving Sim's native ARM64 renderer.

## Step two: Florida Driving Sim logs

Project: [RobinWithoutBatman/florida-driving-sim](https://codeberg.org/RobinWithoutBatman/florida-driving-sim).
The screenshot showed v0.10.7; keep its version alongside any captured logs.

On the Mac that ran the app, use Finder → Go → Go to Folder:

```text
~/Library/Logs/florida-driving-sim/
```

Collect `latest.jsonl`, `latest.stderr.log`, and `launcher.jsonl` immediately
after the affected run. The two `latest` entries point to per-run files and
change on subsequent launches. To preserve an older run, select its matching
`run-*.jsonl` and `run-*.stderr.log` pair instead. Raw logs can contain local paths;
review them before sharing and do not commit them here.

The v0.10.7 **Send report** action builds a sanitized ZIP in a temporary directory
and submits it to the project's issue relay; it is not a local-only export.
The error fallback **Save logs & open Codeberg instead** saves to Downloads
(or `~/Library/Logs/florida-driving-sim/reports/`) and opens the issue form.
Neither action is necessary to collect the existing local files.

Source references for this behavior:

- [RuntimePaths.swift, v0.10.7](https://codeberg.org/RobinWithoutBatman/florida-driving-sim/src/tag/v0.10.7/apps/launcher/Sources/LauncherCore/RuntimePaths.swift)
- [RuntimeController+Launch.swift, v0.10.7](https://codeberg.org/RobinWithoutBatman/florida-driving-sim/src/tag/v0.10.7/apps/launcher/Sources/LauncherCore/RuntimeController%2BLaunch.swift)
- [ReportIssueDialogView.swift, v0.10.7](https://codeberg.org/RobinWithoutBatman/florida-driving-sim/src/tag/v0.10.7/apps/launcher/Sources/FloridaDrivingSimLauncher/ReportIssueDialogView.swift)

The native ARM64 route requires macOS 27+ and the Apple CrossArchitecture
components. Logs and a compatible runtime host are needed before choosing and
verifying a targeted change; replacing x86/x64 WineD3D DLLs is not itself that fix.

## Step two: FasterMP client package

The specific Windows files supplied for this step are a FasterMP manual-install
set: `sixm_host.dll`, `sixm.dll`, `host-source.json`, `README.txt`, `LICENSE.txt`
and `RNNOISE-LICENSE.txt`. Those files are GPL FasterMP client/host DLLs for
Larp-derived loaders. They are not WineD3D, and they are not a GTA title.

Check a local copy without loading it:

```sh
python3 scripts/check_fastermp.py /path/to/fastermp-folder --fetch-official
python3 -m unittest discover -s tests -v
```

`--fetch-official` downloads the current
[fastermp.app SHA256SUMS](https://fastermp.app/downloads/SHA256SUMS.txt) and
[update.json](https://fastermp.app/downloads/update.json), then requires both
DLLs to match that release.

On 29 Dec 2026 AEDT the official client was **build 214**:

- `sixm.dll` `c10d36f76b7bd0e8ff12d1824d28e95e455a114b80836b188f3ba3ffaba64061`
- `sixm_host.dll` `e0425a709b9c8a524e3d43d4de42dd99fd14444c03f85a271afe26273ae18d41`

The uploaded sample did **not** match that release:

- uploaded `sixm.dll` `82a0d43510fd3bec581f8f49dfc7de3179eb11090a500ebb880fbcd4950516c3`
- uploaded `sixm_host.dll` `e24e3fc7bf353195d1ca037fc806887f07387b90db08beb0b78e3434d37bce11`
- uploaded `host-source.json` still pins GitHub `p11.202`

Both uploaded DLLs and the official 214 DLLs are unsigned x86-64 PE32+ files
exporting `larp_mod_main`. The client also imports Windows `d3d12.dll`
(`D3D12CreateDevice`, `D3D12SerializeRootSignature`) and `dxgi.dll`, embeds
`sixm-nui-host.exe`, and looks for Microsoft WebView2. The host imports
`dxgi.dll!CreateDXGIFactory2`. Wine 12.0-rc3 implements Windows `d3d12.dll`
through vkd3d, not through WineD3D. WineD3D covers Direct3D 1–11 only.

Florida Driving Sim v1.1.0 loads FasterMP as `FDS_MODS=FasterMP` from
`mods/FasterMP/`, initializes `sixm.dll` through Mod API v4 on game build
`1.0.2.1`, and skips `sixm_host.dll` when those script hooks are present.
On the Direct Metal path it seeds `no-egui.txt`, `no-nui-browser.txt` and
`no-nui-console.txt`, then intercepts `sixm-nui-host.exe` so server pages
render in FDS's `WKWebView` stage. The game itself renders through FDS Metal
or D3DMetal, not through the WineD3D Windows baseline in this repository.
FDS sets `SIXM_TITLE_BASE` for FasterMP; it does not set `LARP_MODS` or
`SIXM_RUNNER`. The client strings name runners `larp`, `vodka`, `minix`,
`sdarner`, `jaxere` and `victory`.

A current official FasterMP package is the first specific fix. A tailored
WineD3D rebuild is not justified by these files.

### What in the DLLs interferes, and how to fix it

These are Windows loader facts from the PE import tables and from
`LoadLibrary` on this Apple-silicon Mac. Loading the DLLs does not need the
internet. After `sixm.dll` is running, F8 opens the FasterMP server browser
and F9 opens the `sixm console`.

`sixm.dll` statically imports `d3d12.dll` and `bcryptprimitives.dll`.
`sixm_host.dll` statically imports `bcryptprimitives.dll` and
`dxgi.dll!CreateDXGIFactory2`. Both files are x86-64 PE32+ DLLs.

On Florida Driving Sim's bundled Wine 11 (`wine-cx`):

- `d3d12.dll`, `dxgi.dll` and `bcryptprimitives.dll` are present.
- Official build 214 and the uploaded pair both load. `larp_mod_main` resolves
  on both `sixm.dll` files. The host also exports `sixm_host_abi_version`,
  `sixm_host_api_size` and `SIXM_HELPER_VERSION`.
- FDS then skips `sixm_host.dll` when Mod API v4 script hooks exist, because
  the host is the standalone DXGI/Larp bridge.

On WineHQ Staging 5.7 (`wine-5.7 (Staging)`), both pairs fail `LoadLibrary`
with Windows error 126:

- `sixm_host.dll`: `Library bcryptprimitives.dll ... not found`
- `sixm.dll`: `Library d3d12.dll ... not found` and
  `Library bcryptprimitives.dll ... not found`
- Staging 5.7 does provide `dxgi.dll!CreateDXGIFactory2` and
  `wined3d.dll!wined3d_create`. WineD3D covers Direct3D 1–11, so it cannot
  satisfy the client's `d3d12.dll` import.

Fix, in order:

1. Run FasterMP on Florida Driving Sim's Wine 11 / Metal path, which already
   ships `d3d12.dll` and `bcryptprimitives.dll`.
2. Keep one matching FasterMP pair in `mods/FasterMP/`. Prefer the current
   official hashes above.
3. Use F8 for the server browser. A filled list means the DLL is loaded and
   the directory lookup succeeded.
4. Leave WineD3D and WineHQ Staging 5.7 out of this FasterMP path. Staging 5.7
   is missing the Windows DLLs these files import.

LoadLibrary success is the loader check. In-game F8 with a populated server
list is the runtime check on the Mac that is playing. Installed hashes,
`.fds-version.json`, and `sixm-host.log` or the latest `online-*.jsonl` still
confirm which pair that Mac actually loaded.

### Wine for the inject/load part

Schnallbox SixM is a native Mac server list. It does not inject `sixm.dll`.
The Wine side of that split has to supply the imports above and then load
both DLLs.

On 29 Dec 2026 AEDT a dedicated prefix using Florida Driving Sim `wine-11.0`
did that:

```sh
sh scripts/probe-sixm-wine.sh
```

The probe resolved `d3d12.dll!D3D12CreateDevice`,
`d3d12.dll!D3D12SerializeRootSignature`, `dxgi.dll!CreateDXGIFactory2` and
`bcryptprimitives.dll`, then loaded official `sixm_host.dll` and `sixm.dll`
with `larp_mod_main`. WineHQ Staging 5.7 still fails the same probe because
`d3d12.dll` and `bcryptprimitives.dll` are absent. This checks the loader.
It does not start GTA or join a server.
