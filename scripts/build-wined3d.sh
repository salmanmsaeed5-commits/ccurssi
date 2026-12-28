#!/bin/bash
# Cross-build the Windows graphics DLLs, not a macOS Wine installation.
set -euo pipefail

ROOT="${WINE_BUILD_ROOT:-$HOME/wine-dirs}"
VERSION=12.0-rc3
ARCHIVE="wine-$VERSION.tar.xz"
URL="https://dl.winehq.org/wine/source/12.0/$ARCHIVE"
SHA512=235845647c7a1e815537ff1e6650b7226ca37c03c55288b06e5f82980dc30cd53a048310811c89c05a94a14142cdbdfd08e855b6cee093c994efcea900a80c9f
JOBS="${JOBS:-2}"
BREW_PREFIX="$(brew --prefix)"
export PATH="$BREW_PREFIX/opt/bison/bin:$BREW_PREFIX/bin:$PATH"

mkdir -p "$ROOT"
cd "$ROOT"
ROOT="$PWD"
SOURCE="$ROOT/wine-$VERSION"
TOOLS="$ROOT/wine-$VERSION-build-tools"
if [ ! -f "$ARCHIVE" ]; then
    curl --fail --location --retry 3 --output "$ARCHIVE.part" "$URL"
    mv "$ARCHIVE.part" "$ARCHIVE"
fi
# Digest from WineHQ's source/12.0/sha512sums.asc, retrieved over HTTPS.
# This verifies the digest, not the OpenPGP signature.
printf '%s  %s\n' "$SHA512" "$ARCHIVE" | shasum -a 512 --check -
if [ ! -d "$SOURCE" ]; then
    tar -xf "$ARCHIVE"
fi
mkdir -p "$TOOLS"
cd "$TOOLS"
"$SOURCE/configure" --enable-archs=none --without-x --without-freetype --disable-tests
make -j"$JOBS" tools

for arch in ${ARCHS:-win32 win64}; do
    case "$arch" in
        win32) triplet=i686-w64-mingw32; pe=i386; flags=(--disable-win64) ;;
        win64) triplet=x86_64-w64-mingw32; pe=x86_64; flags=(--enable-win64) ;;
        *) printf 'Unsupported architecture: %s\n' "$arch" >&2; exit 1 ;;
    esac
    build="$ROOT/wine-$VERSION-build-$arch"
    output="$ROOT/wined3d-$VERSION-$arch"
    mkdir -p "$build" "$output"
    cd "$build"
    "$SOURCE/configure" --host="$triplet" "${flags[@]}" \
        --with-wine-tools="$TOOLS" --without-x --without-freetype \
        --disable-kernel32 --disable-tests \
        CFLAGS="-O2 -DWINE_NOWINSOCK -DUSE_WIN32_OPENGL -DUSE_WIN32_VULKAN" \
        CROSSCFLAGS="-O2 -DWINE_NOWINSOCK -DUSE_WIN32_OPENGL -DUSE_WIN32_VULKAN" \
        LDFLAGS="-static-libgcc" CROSSLDFLAGS="-static-libgcc"
    modules=(wined3d ddraw d3d9 d3d10 d3d10core d3d10_1 d3d11 dxgi d3dcompiler_39)
    # Upstream restricts d3d8 to i386 in dlls/d3d8/Makefile.in.
    if [ "$arch" = win32 ]; then
        modules+=(d3d8)
    fi
    targets=()
    for module in "${modules[@]}"; do
        targets+=("dlls/$module/$pe-windows/$module.dll")
    done
    make -j"$JOBS" "${targets[@]}"
    for module in "${modules[@]}"; do
        "$triplet-strip" --strip-unneeded \
            -o "$output/$module.dll" "dlls/$module/$pe-windows/$module.dll"
    done
    cp "$SOURCE/COPYING.LIB" "$output/COPYING.LIB"
    {
        printf 'WineD3D for Windows — unpatched source build\n'
        printf 'Version: %s\nArchitecture: %s\nSource: %s\n' "$VERSION" "$pe" "$URL"
        printf 'Source SHA-512: %s\n' "$SHA512"
        printf '\nMatch DLL architecture to the Windows application, not the operating system.\n'
        printf 'Use app-local DLLs only; do not replace Windows system DLLs.\n'
        printf 'DirectDraw: ddraw.dll + wined3d.dll\n'
        if [ "$arch" = win32 ]; then
            printf 'D3D8: d3d8.dll + wined3d.dll\n'
        else
            printf 'D3D8 is 32-bit only in this upstream Wine release.\n'
        fi
        printf 'D3D9: d3d9.dll + wined3d.dll\n'
        printf 'D3D10/11: relevant d3d10*.dll/d3d11.dll + dxgi.dll + wined3d.dll + d3dcompiler_39.dll\n'
        printf 'Requires Windows system libraries, including the Universal C Runtime.\n'
        printf 'This is not a D3D12/Metal renderer or a macOS Wine installation.\n'
        printf 'Compatibility depends on the application and graphics driver.\n'
        printf 'Cross-compiled on macOS; Windows runtime testing is still required.\n'
    } > "$output/README.txt"
    "$triplet-gcc" --version > "$output/TOOLCHAIN.txt"
    (cd "$output" && shasum -a 256 ./*.dll > SHA256SUMS)
    printf '\nBuilt %s\n' "$output"
done
