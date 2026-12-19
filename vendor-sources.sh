#!/bin/bash
# Produce OpenCode's offline sources. Requires a working `bun`, cargo, and git.
#
# Rule: no prebuilt binaries. bun install is JS-only (--ignore-scripts,
# --omit=optional). Do not pull npm optional native packages
# (@opentui/core-linux-*, @ff-labs/fff-bin-*, @rolldown/binding-*, …).
# Those .so/.node files are prebuilts. %build compiles libopentui.so (Zig),
# libfff_c.so (Rust), opencode-pty (Rust, system libghostty-vt), and
# @parcel/watcher from source.
#
# fff 0.10.5 and OpenTUI 0.9.18 (Zig 0.17.1, zig-deps vendored) are packed
# separately (fff-0.10.5-with-vendor.tar.xz, opentui-zig-0.9.18.tar.xz).
# This script does not regenerate them.
#
# 2.6 dropped packages/app. The CLI install has no rolldown, no
# @tailwindcss/oxide, and no lightningcss 1.32. Vite 7 devDependencies
# (rollup 4.62.4, lightningcss 1.33.0) are JS-only; script/build.ts does
# not load them. There is no vite-natives tarball.
#
# Put TMPDIR on a real disk. /tmp is often a small tmpfs, and node_modules
# does not fit there.
set -euo pipefail

VERSION="${1:-2.6.4}"
HERE=$(cd "$(dirname "$0")" && pwd)
WORKDIR=$(mktemp -d -p "${TMPDIR:-$HERE}")
export TMPDIR="$WORKDIR"
trap 'rm -rf "$WORKDIR"' EXIT

TGZ="$HERE/opencode-${VERSION}.tar.gz"
if [ ! -f "$TGZ" ]; then
	curl -fL -o "$TGZ" \
		"https://github.com/anomalyco/opencode/archive/v${VERSION}/opencode-${VERSION}.tar.gz"
fi

tar -xf "$TGZ" -C "$WORKDIR"
SRC="$WORKDIR/opencode-${VERSION}"

echo "==> bun install --ignore-scripts (JS only, host platform)"
(
	cd "$SRC"
	export HOME="$WORKDIR/home"
	mkdir -p "$HOME"
	# cli is the TUI binary. The root package pulls the workspace
	# packages the CLI imports. Optional deps are the prebuilt natives.
	# @opencode/app was removed in 2.6.
	bun install --frozen-lockfile --ignore-scripts --omit=optional --no-progress \
		--filter './' \
		--filter '@opencode/cli'

	# JS wrappers only — never pack ELF/PE/Mach-O natives or npm tool binaries.
	find . -type f \( \
		-name '*.so' -o -name '*.node' -o -name '*.dll' -o -name '*.dylib' -o \
		-name '*.exe' -o -name '*.a' -o -name '*.bare' -o \
		-name 'esbuild' -o -name 'turbo' -o -name 'oxlint' \
		\) -delete
	find . -type f \( -name 'sst' -o -name 'rollup' -o -name 'lightningcss' -o -name 'rolldown' \) -delete
	# Catch natives that do not use a conventional extension (xsel, tsgo, …).
	find . -type f ! -name '*.js' ! -name '*.ts' ! -name '*.json' ! -name '*.md' \
		! -name '*.map' ! -name '*.wasm' -print0 |
		xargs -0 -r file -N |
		awk -F': ' '$2 ~ /^(ELF|PE32|Mach-O|MS-DOS)/ { print $1 }' |
		xargs -r rm -f
	# Drop leftover platform packages; %build recreates the host one
	# next to the library it just compiled.
	find . -type d \( \
		-name 'core-linux-*' -o \
		-name 'core-darwin-*' -o \
		-name 'core-win32-*' -o \
		-name 'fff-bin-*' -o \
		-name 'watcher-linux-*' -o \
		-name 'watcher-darwin-*' -o \
		-name 'watcher-win32-*' -o \
		-name 'pty-linux-*' -o \
		-name 'pty-darwin-*' -o \
		-name 'pty-win32-*' -o \
		-name 'node-pty-*' -o \
		-name 'ffi-rs-*' -o \
		-name 'binding-linux-*' -o \
		-name 'binding-darwin-*' -o \
		-name 'binding-win32-*' -o \
		-name 'binding-android-*' -o \
		-name 'binding-freebsd-*' -o \
		-name 'oxide-linux-*' -o \
		-name 'oxide-darwin-*' -o \
		-name 'oxide-win32-*' -o \
		-name 'rollup-linux-*' -o \
		-name 'rollup-darwin-*' -o \
		-name 'rollup-win32-*' \
		\) -prune -exec rm -rf {} +

	# Isolated installs keep real modules under node_modules/.bun and
	# only symlinks under packages/*/node_modules. An unmatched glob
	# must not drop those symlinks: bun cannot resolve @opentui/core
	# from packages/cli without them.
	echo "==> filtered native package versions"
	python - <<'PY'
import json
from pathlib import Path
wanted = {"lightningcss", "rolldown", "rollup", "@tailwindcss/oxide"}
for path in Path(".").rglob("package.json"):
    if "node_modules" not in path.parts:
        continue
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        continue
    name = data.get("name")
    if name not in wanted:
        continue
    print(f"{name} {data.get('version')} {path}")
PY

	shopt -s nullglob
	paths=(node_modules packages/*/node_modules packages/*/*/node_modules)
	tar -cf - "${paths[@]}" | xz -T0 -c > "$HERE/opencode-${VERSION}-node_modules.tar.xz"
)

echo "==> models.dev catalog snapshot"
# Same trim and validation the release build uses. The script fetches
# https://models.opencode.ai plus ModelsDev.catalogPath.
(
	cd "$SRC/packages/core"
	bun ./script/update-models-snapshot.ts "$HERE/models-dev-api.json"
)

# opencode-pty links system libghostty-vt. Vendor the Rust crates only.
# Do not fetch Ghostty; Patch0 replaces build.rs.
echo "==> cargo vendor opencode-pty"
(
	cd "$SRC/packages/process-daemon"
	rm -rf cargo-vendor .cargo
	rm -f rust-toolchain.toml
	mkdir -p .cargo
	# cargo prints the source replacement and does not write it.
	cargo vendor --locked cargo-vendor > .cargo/config.toml
)
tar -C "$SRC/packages/process-daemon" -cJf "$HERE/opencode-pty-vendor.tar.xz" .cargo cargo-vendor

echo
echo "Store these with abb store (remove replaced keys from .abf.yml first):"
echo "  $TGZ"
echo "  $HERE/opencode-${VERSION}-node_modules.tar.xz"
echo "  $HERE/models-dev-api.json"
echo "  $HERE/opentui-zig-0.9.18.tar.xz"
echo "  $HERE/fff-0.10.5-with-vendor.tar.xz"
echo "  $HERE/opencode-pty-vendor.tar.xz"
