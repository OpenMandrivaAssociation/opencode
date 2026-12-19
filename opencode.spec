# OpenCode CLI. Production artifact is a bun --compile standalone binary.
# node_modules is vendored (see vendor-sources.sh) because ABF has no
# network. Native code is compiled in %%build. npm prebuilt ELF and
# .node files are not shipped. Photon and tree-sitter stay as the
# WebAssembly modules those packages import.
#
# Depends on bun, which is the hard package — see ../bun/bun.spec.
# Cooker bun is 1.4.2; upstream asks for bun@1.4.4. %%prep relaxes that
# check the same way nix does. 1.4.2 does not satisfy ^1.4.4.
#
# Main package is the TUI/CLI. 2.6.0 moved the browser UI off Electron
# onto the Rune runtime (packages/desktop, wasm32). That bundle is left
# out, the same choice as nix --skip-web-ui. opencode-web is this same
# headless binary under a second name. `opencode serve` is the local
# API. Desktop is out of scope.
#
# opencode-pty (persistent terminals) links the system libghostty-vt
# (1.0 ABI; cooker ships 1.1), the same library kwi uses. Upstream
# build.rs fetches a Zig revision and builds a static archive. Patch0
# links with pkg-config instead and matches the 1.0 ABI. The CLI looks
# for `opencode-pty` on PATH. Ordinary PTYs use bun-pty.
#
# First time, on a networked machine (after bun is installed):
#   ./vendor-sources.sh
#   abb store opencode-VERSION.tar.gz opencode-VERSION-node_modules.tar.xz \
#     models-dev-api.json opentui-zig-0.9.18.tar.xz \
#     fff-0.10.5-with-vendor.tar.xz \
#     opencode-pty-vendor.tar.xz
# Remove a replaced key from .abf.yml before abb store reuses its name.
# vendor-sources.sh does not regenerate OpenTUI or fff. Pack OpenTUI
# from the @opentui/core tag with its zig-deps extracted (Source3).

# bun --compile emits a standalone binary; there is no debugsource.
%define debug_package %{nil}

%ifarch aarch64
%define bun_cpu arm64
%else
%define bun_cpu x64
%endif

# %%{_gnu} is the toolchain ABI suffix: -gnu, -musl, -uclibc,
# plus ARM variants (-gnueabihf, -musleabihf, -uclibceabihf, ...).
%define libc_family %(echo '%{_gnu}' | sed 's/^-//;s/eabi.*//')

# fff/opentui/vite JS loaders only know gnu vs musl path names.
# The matching .so/.node is always compiled here against the host libc.
# musl uses the *-musl names; glibc and uclibc-ng use the non-musl names.
%if "%{libc_family}" == "musl"
%define fff_libc musl
%define opentui_libc musl
%define opentui_pkg_suffix -musl
%define native_abi musl
%else
%define fff_libc gnu
%define opentui_libc glibc
%define opentui_pkg_suffix %{nil}
%define native_abi gnu
%endif

Name:		opencode
Version:	2.6.4
Release:	1
Summary:	Open-source AI coding agent
Group:		Development/Other
License:	MIT
URL:		https://opencode.ai/
Source0:	https://github.com/anomalyco/opencode/archive/v%{version}/opencode-%{version}.tar.gz
# bun install --frozen-lockfile --ignore-scripts, then strip all natives.
# Includes packages/*/node_modules symlinks into node_modules/.bun.
Source1:	opencode-%{version}-node_modules.tar.xz
# Trimmed models catalog from packages/core/script/update-models-snapshot.ts
# (https://models.opencode.ai). Fetched at vendor time, not build time.
Source2:	models-dev-api.json
# OpenTUI 0.9.18 Zig core (upstream minimum Zig 0.17.1). yoga, uucode
# and ghostty are vendored from upstream zig-deps; no prebuilt libopentui.
# build.zig skips Zig's broken amxtf32intrin.h, compiles Yoga with
# the system c++, and skips Zig's static libc++ on Linux.
Source3:	opentui-zig-0.9.18.tar.xz
# fff 0.10.5 crate sources + cargo-vendor (no rust-toolchain, no Windows import libs)
Source4:	fff-0.10.5-with-vendor.tar.xz
# Rust crates for packages/process-daemon (0.6.1). Not Ghostty source.
# lightningcss, rolldown, and tailwind oxide are not in the CLI install
# that bun --compile loads. Vite 7 devDependencies (rollup 4.62.4,
# lightningcss 1.33.0) stay JS-only in node_modules.
Source5:	opencode-pty-vendor.tar.xz
Patch0:	opencode-2.2.6-libghostty-1.0.patch

BuildRequires:	bun
BuildRequires:	nodejs
BuildRequires:	libstdc++-devel
BuildRequires:	zig
BuildRequires:	rust
BuildRequires:	cargo
BuildRequires:	python
BuildRequires:	git
BuildRequires:	make
# opencode-pty. The devel package requires pkg-config and libghostty-vt.
BuildRequires:	pkgconfig(libghostty-vt) >= 1.0

# Runtime: the compiled binary shells out to rg for codebase search.
# OpenMandriva's rg is the grep-based C++ ripgrep implementation
# (ripgrep-compatible CLI, including --json / --hidden / --glob).
Requires:	rg
Requires:	git
Requires:	%{name}-pty = %{EVRD}

# fzf is used by some picker flows; available in cooker.
Requires:	fzf

%description
OpenCode is an open-source AI coding agent. It talks to any LLM provider
(or a local model) and edits a project from a terminal UI.

This package builds the official bun-compiled CLI from source. The TUI
library (OpenTUI) and the file finder (fff) are compiled here against
the host libc. @parcel/watcher is rebuilt from its vendored C++ sources.
Prebuilt npm ELF and .node files are left out of the package.

The Rune browser UI ships with the desktop app, which is out of scope.
`opencode serve` starts the local API. Persistent terminals use
opencode-pty.

%package web
Summary:	OpenCode headless CLI (opencode-web)
Group:		Development/Other
Requires:	rg
Requires:	git
Requires:	fzf
Requires:	%{name}-pty = %{EVRD}

%description web
The opencode-web binary is the same headless CLI as the main package,
kept so existing callers of this name still work. 2.6 moved the browser
UI onto the Rune desktop runtime. That wasm bundle is out of scope
here, so `opencode-web serve` starts the local API.

This is a standalone bun --compile binary. Persistent terminals use
opencode-pty.

%package pty
Summary:	Persistent terminal daemon for OpenCode
Group:		Development/Other

%description pty
opencode-pty keeps OpenCode terminals alive across client reconnects.
It links the system libghostty-vt (1.0 ABI), the same library kwi uses.
The OpenCode CLIs exec `opencode-pty` from PATH.

%prep
%autosetup -p1 -n opencode-%{version}

# Relax the bun version pin. Cooker bun is 1.4.2; upstream package.json
# asks for bun@1.4.4 (^1.4.4). Nix does the same substitution.
sed -i \
	's/throw new Error(`This script requires bun@/console.warn(`Warning: This script requires bun@/' \
	packages/script/src/index.ts

# Bun 1.4's built-in ws exports WebSocketServer, but not extension or
# subprotocol. The named reexport crashes the compiled binary at startup:
# SyntaxError: Export named 'extension' not found in module 'ws'.
sed -i \
	's/createWebSocketStream, extension, Receiver, Sender, subprotocol, WebSocket/createWebSocketStream, Receiver, Sender, WebSocket/' \
	packages/cli/script/build.ts

tar -xf %{S:1}
tar -xf %{S:3}
tar -xf %{S:4}

# --single keeps the glibc target (abi is undefined on that entry).
# On musl, keep the musl entry instead. The ?? defaults already name
# glibc/gnu, and a musl entry carries abi: "musl".
OPENCODE_LIBC_FAMILY="%{libc_family}" python - <<'PY'
import os
from pathlib import Path
p = Path("packages/cli/script/build.ts")
text = p.read_text()
for needle in (
	'if (item.abi !== undefined) return false',
	'item.abi ?? "glibc"',
	'item.abi ?? "gnu"',
):
	if needle not in text:
		raise SystemExit(f"build.ts libc define not found: {needle}")
if os.environ["OPENCODE_LIBC_FAMILY"] == "musl":
	text = text.replace(
		'if (item.abi !== undefined) return false',
		'if (item.abi !== "musl") return false',
		1,
	)
	p.write_text(text)
PY

# Do not embed opencode-pty. A blob would hide DT_NEEDED from the
# ELF generator, so this package would not require libghostty-vt.
# Missing the npm package must not fail the CLI build. Both CLIs
# then exec `opencode-pty` from PATH.
python - <<'PY'
from pathlib import Path
p = Path("packages/cli/script/opencode-pty.ts")
text = p.read_text()
old = """  const source = local
    ? path.resolve(local)
    : (signed ?? pty.resolve(`${name}/bin/${target.platform === "win32" ? "opencode-pty.exe" : "opencode-pty"}`))
"""
new = """  let source: string
  try {
    source = local
      ? path.resolve(local)
      : (signed ?? pty.resolve(`${name}/bin/${target.platform === "win32" ? "opencode-pty.exe" : "opencode-pty"}`))
  } catch (error) {
    console.warn(`opencode-pty native binary unavailable (${name}): ${error}`)
    return undefined
  }
"""
if old not in text:
	raise SystemExit("opencode-pty.ts resolve block not found")
p.write_text(text.replace(old, new, 1))
PY

# @number0/iroh-* is a prebuilt .node, and the vendor tree only has the
# x86_64 packages. Upstream leaves the binding unset when a target has
# no Iroh build (Intel Macs). Machine links then stay on WebSockets.
python - <<'PY'
from pathlib import Path
p = Path("packages/cli/script/build.ts")
text = p.read_text()
old = """  const irohPackage =
    item.os === "darwin" && item.arch === "x64"
      ? undefined
      : `@number0/iroh-${item.os}-${item.arch}${item.os === "linux" ? `-${item.abi === "musl" ? "musl" : "gnu"}` : item.os === "win32" ? "-msvc" : ""}`
"""
new = """  // No prebuilt @number0/iroh native addon. Machine links use WebSockets.
  const irohPackage = undefined
"""
if old not in text:
	raise SystemExit("irohPackage block not found")
p.write_text(text.replace(old, new, 1))
PY

# Anything that looks like a prebuilt native must not reach %build.
# The from-source .so files are staged later, after this sweep.
find node_modules packages -type f \( \
	-name '*.so' -o \
	-name '*.node' -o \
	-name '*.dll' -o \
	-name '*.dylib' -o \
	-name '*.exe' -o \
	-name '*.bare' -o \
	-name 'esbuild' \
	\) -delete 2>/dev/null || :
find node_modules packages -type f ! -name '*.js' ! -name '*.ts' ! -name '*.json' \
	! -name '*.md' ! -name '*.map' ! -name '*.wasm' -print0 2>/dev/null |
	xargs -0 -r file -N |
	awk -F': ' '$2 ~ /^(ELF|PE32|Mach-O|MS-DOS)/ { print $1 }' |
	xargs -r rm -f

# Rust vendor for opencode-pty. Extract after the native sweep: the
# vendor contains winapi import libraries whose checksums must stay
# intact. Never let rust-toolchain.toml talk to rustup.
tar -C packages/process-daemon -xf %{S:5}
rm -f packages/process-daemon/rust-toolchain.toml

install -m0644 %{S:2} models-dev-api.json
cp -a models-dev-api.json packages/core/src/models-dev/snapshot.txt

%build
set -o pipefail
export HOME=$(mktemp -d)
export OPENCODE_VERSION=%{version}
export OPENCODE_CHANNEL=prod
export OPENCODE_DISABLE_MODELS_FETCH=1
export OPENCODE_DISABLE_AUTOUPDATE=1
export OPENCODE_MODELS_SNAPSHOT="$PWD/models-dev-api.json"
export npm_config_nodedir=/usr
export BUN_INSTALL_CACHE_DIR="$PWD/.bun-cache"
export npm_config_offline=true
export npm_config_ignore_scripts=true
export GIT_TERMINAL_PROMPT=0
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_CONFIG_NOSYSTEM=1
export CARGO_NET_OFFLINE=true
export CARGO_HOME="$PWD/.cargo-home"
mkdir -p "$CARGO_HOME"

# --- libfff_c.so from vendored Rust ---
(
	cd fff-0.10.5
	# Never let a rust-toolchain.toml talk to rustup; ABF is offline.
	rm -f rust-toolchain.toml
	# winapi 0.3.9 lists unused Windows-gnu import-lib crates as
	# target deps. cargo --offline still requires them in vendor/.
	# Drop the deps instead of shipping ~100MB of Windows .a files.
	if [ -f cargo-vendor/winapi/Cargo.toml ]; then
		sed -i \
			-e '/target.i686-pc-windows-gnu.dependencies.winapi-i686-pc-windows-gnu/,+1d' \
			-e '/target.x86_64-pc-windows-gnu.dependencies.winapi-x86_64-pc-windows-gnu/,+1d' \
			cargo-vendor/winapi/Cargo.toml
		python - <<'PY'
import hashlib, json
from pathlib import Path
p = Path("cargo-vendor/winapi/Cargo.toml")
cpath = Path("cargo-vendor/winapi/.cargo-checksum.json")
data = json.loads(cpath.read_text())
data["files"]["Cargo.toml"] = hashlib.sha256(p.read_bytes()).hexdigest()
cpath.write_text(json.dumps(data, separators=(",", ":")))
PY
	fi
	# --offline is enough: vendor replaces crates.io. --frozen
	# fights the winapi target-dep edit below.
	cargo build --release -p fff-c --offline
)
FFF_SO="$PWD/fff-0.10.5/target/release/libfff_c.so"
test -f "$FFF_SO"

# --- libopentui.so from OpenTUI 0.9.18 ---
# Yoga is compiled by build.zig with the system c++ (addSystemCxxObject).
# Zig 0.17's CLI flag is --release=fast, not -Doptimize=ReleaseFast.
# The AMX-TF32 translate-c skip is in this tree's build.zig.
# No FFmpeg prefix: the video shim builds with OTV_NO_FFMPEG.
(
	cd opentui-zig-0.9.18
%if "%{libc_family}" == "musl"
%ifarch aarch64
	zig build --release=fast -Dlibrary-target=aarch64-linux-musl
%else
	zig build --release=fast -Dlibrary-target=x86_64-linux-musl
%endif
%else
%ifarch aarch64
	zig build --release=fast -Dlibrary-target=aarch64-linux-gnu.2.17
%else
	zig build --release=fast -Dlibrary-target=x86_64-linux-gnu.2.17
%endif
%endif
)
OPENTUI_SO=$(find opentui-zig-0.9.18 -name libopentui.so ! -path '*/.zig-cache/*' | head -n1)
test -n "$OPENTUI_SO" -a -f "$OPENTUI_SO"

# bun --compile only embeds statically analyzable type:file imports.
# Stage host-arch packages that look like the npm optional wrappers,
# but with the .so we just compiled.
stage_opentui() {
	local dest="$1"
	# bun isolated linker may have left a symlink here.
	rm -rf "$dest"
	mkdir -p "$dest"
	cat > "$dest/package.json" <<EOF
{
  "name": "@opentui/core-linux-%{bun_cpu}%{opentui_pkg_suffix}",
  "version": "0.9.18",
  "type": "module",
  "main": "index.js",
  "exports": {
    ".": {
      "bun": "./index.bun.js",
      "import": "./index.js"
    }
  },
  "os": ["linux"],
  "cpu": ["%{bun_cpu}"]
}
EOF
	printf '%s\n' \
		'const module = await import("./libopentui.so", { with: { type: "file" } })' \
		'export default module.default' \
		> "$dest/index.bun.js"
	printf '%s\n' \
		'import { fileURLToPath } from "node:url"' \
		'export default fileURLToPath(new URL("./libopentui.so", import.meta.url))' \
		> "$dest/index.js"
	cp -a "$OPENTUI_SO" "$dest/libopentui.so"
}

stage_fff() {
	local dest="$1"
	rm -rf "$dest"
	mkdir -p "$dest"
	cat > "$dest/package.json" <<EOF
{
  "name": "@ff-labs/fff-bin-linux-%{bun_cpu}-%{fff_libc}",
  "version": "0.10.5",
  "main": "libfff_c.so",
  "os": ["linux"],
  "cpu": ["%{bun_cpu}"],
  "libc": ["%{opentui_libc}"]
}
EOF
	cp -a "$FFF_SO" "$dest/libfff_c.so"
}

# Isolated bun layout plus classic node_modules so either resolver works.
stage_opentui "node_modules/@opentui/core-linux-%{bun_cpu}%{opentui_pkg_suffix}"
stage_opentui "node_modules/.bun/node_modules/@opentui/core-linux-%{bun_cpu}%{opentui_pkg_suffix}"
stage_fff "node_modules/@ff-labs/fff-bin-linux-%{bun_cpu}-%{fff_libc}"
stage_fff "node_modules/.bun/node_modules/@ff-labs/fff-bin-linux-%{bun_cpu}-%{fff_libc}"

# Next to the already-vendored @opentui/core / @ff-labs/fff-bun installs.
for coredir in node_modules/.bun/@opentui+core@*/node_modules; do
	[ -d "$coredir" ] || continue
	stage_opentui "$coredir/@opentui/core-linux-%{bun_cpu}%{opentui_pkg_suffix}"
done
for fffdir in node_modules/.bun/@ff-labs+fff-bun@*/node_modules/@ff-labs; do
	[ -d "$fffdir" ] || continue
	stage_fff "$fffdir/fff-bin-linux-%{bun_cpu}-%{fff_libc}"
done

# --- @parcel/watcher from the vendored C++ sources ---
# The CLI build rewrites watcher-binding.ts to
# require("@parcel/watcher-linux-$cpu-glibc"). node-gyp must not
# download headers; cooker has them under /usr/include/node.
# aarch64 keeps node-gyp under /usr/lib64, x86_64 under /usr/lib.
(
	cd node_modules/.bun/@parcel+watcher@2.5.1/node_modules/@parcel/watcher
	NODE_GYP=$(find /usr/lib /usr/lib64 -path '*/node-gyp/bin/node-gyp.js' -print -quit)
	test -n "$NODE_GYP"
	node "$NODE_GYP" rebuild --nodedir=/usr
)
WATCHER_NODE="$PWD/node_modules/.bun/@parcel+watcher@2.5.1/node_modules/@parcel/watcher/build/Release/watcher.node"
test -f "$WATCHER_NODE"

stage_watcher() {
	local dest="$1"
	rm -rf "$dest"
	mkdir -p "$dest"
	cat > "$dest/package.json" <<EOF
{
  "name": "@parcel/watcher-linux-%{bun_cpu}-%{opentui_libc}",
  "version": "2.5.1",
  "main": "watcher.node",
  "os": ["linux"],
  "cpu": ["%{bun_cpu}"]
}
EOF
	cp -a "$WATCHER_NODE" "$dest/watcher.node"
}
for watcher_dest in \
	packages/cli/node_modules/@parcel/watcher-linux-%{bun_cpu}-%{opentui_libc} \
	packages/core/node_modules/@parcel/watcher-linux-%{bun_cpu}-%{opentui_libc} \
	node_modules/@parcel/watcher-linux-%{bun_cpu}-%{opentui_libc} \
	node_modules/.bun/node_modules/@parcel/watcher-linux-%{bun_cpu}-%{opentui_libc}
do
	stage_watcher "$watcher_dest"
done

# schema.ts imports prettier. The isolated install links it from
# packages that format generated sources, not from the cli package.
if [ ! -e packages/cli/node_modules/prettier ]; then
	prett=$(find node_modules/.bun -maxdepth 1 -type d -name 'prettier@*' | head -n1)
	test -n "$prett"
	ln -s "../../../$prett/node_modules/prettier" packages/cli/node_modules/prettier
fi

# --- opencode-pty against system libghostty-vt ---
(
	cd packages/process-daemon
	cargo build --release --offline --locked
)
test -f packages/process-daemon/target/release/opencode-pty

cd packages/cli
# Headless CLI. --skip-web-ui embeds an empty Rune archive so the build
# does not look for packages/desktop/target/web. --skip-ripgrep: no
# network, and the upstream musl binary stays out. rg comes from PATH.
# opencode and opencode-web are this one binary.
bun --bun ./script/build.ts --single --skip-install --skip-web-ui --skip-ripgrep
mkdir -p ../../dist-cli
cp -a dist/cli-*/bin/opencode ../../dist-cli/opencode
bun --bun ./script/schema.ts "$PWD/schema.json"
cd -

%install
install -Dm0755 dist-cli/opencode \
	%{buildroot}%{_bindir}/opencode
install -Dm0755 dist-cli/opencode \
	%{buildroot}%{_bindir}/opencode-web
install -Dm0644 packages/cli/schema.json \
	%{buildroot}%{_datadir}/opencode/schema.json
install -Dm0755 packages/process-daemon/target/release/opencode-pty \
	%{buildroot}%{_bindir}/opencode-pty

%check
export HOME=$(mktemp -d)
export OPENCODE_DISABLE_MODELS_FETCH=1
export OPENCODE_DISABLE_AUTOUPDATE=1
export PATH="%{buildroot}%{_bindir}:/usr/bin:$PATH"
opencode --version
opencode-web --version
opencode-pty --version | grep -q 'opencode-pty 0.6.1 (protocol 9)'

%files pty
%license packages/process-daemon/LICENSE
%{_bindir}/opencode-pty

%files
%license LICENSE
%doc README.md
%{_bindir}/opencode
%dir %{_datadir}/opencode
%{_datadir}/opencode/schema.json

%files web
%license LICENSE
%{_bindir}/opencode-web
