#!/usr/bin/env python3
"""Package Horizon binaries, assets, and platform bundles cleanly."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import zipfile

LINUX_ARCH_MAP = {
    "linux-x64": ("amd64", "x86_64"),
    "linux-arm64": ("arm64", "aarch64"),
    "linux-riscv64": ("riscv64", "riscv64"),
    "linux-loongarch64": ("loong64", "loongarch64"),
}

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_PNG_TYPES = (
    (16, b"icp4"),
    (32, b"icp5"),
    (64, b"icp6"),
    (128, b"ic07"),
    (256, b"ic08"),
    (512, b"ic09"),
    (1024, b"ic10"),
)

ROOT = Path(__file__).resolve().parents[1]

TARGET_BINS = {
    "macos-arm64": ("horizon", "build/horizon-macos-arm64"),
    "macos-x64": ("horizon", "build/horizon-macos-x64"),
    "linux-x64": ("horizon", "build/horizon-linux-x64"),
    "linux-arm64": ("horizon", "build/horizon-linux-arm64"),
    "linux-riscv64": ("horizon", "build/horizon-linux-riscv64"),
    "linux-loongarch64": ("horizon", "build/horizon-linux-loongarch64"),
    "windows-x64": ("horizon.exe", "build/horizon-windows-x64.exe"),
    "windows-arm64": ("horizon.exe", "build/horizon-windows-arm64.exe"),
    "xuos-x64": ("horizon.xex", "build/horizon.xex"),
    "xuos-arm64": ("horizon-arm64.xex", "build/horizon-arm64.xex"),
}

TARGET_LABELS = {
    "macos-arm64": "macOS Apple Silicon (arm64)",
    "macos-x64": "macOS Intel (x86_64)",
    "linux-x64": "Linux x86_64",
    "linux-arm64": "Linux AArch64 (arm64)",
    "linux-riscv64": "Linux RISC-V 64 (riscv64)",
    "linux-loongarch64": "Linux LoongArch64 (loongarch64)",
    "windows-x64": "Windows x86_64",
    "windows-arm64": "Windows ARM64",
    "xuos-x64": "XUOS x86_64 (.xex)",
    "xuos-arm64": "XUOS AArch64 (.xex)",
}


def host_target() -> str:
    sys_map = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}
    arch_map = {"arm64": "arm64", "ARM64": "arm64", "aarch64": "arm64", "x86_64": "x64", "AMD64": "x64"}
    s = sys_map.get(platform.system())
    a = arch_map.get(platform.machine())
    if not s or not a:
        raise SystemExit(f"Unsupported host: {platform.system()} {platform.machine()}")
    return f"{s}-{a}"


def read_horizon_version() -> str:
    text = (ROOT / "xu.xun").read_text(encoding="utf-8")
    m = re.search(r"^version:\s*!ver\s+([^\s]+)$", text, re.MULTILINE)
    if not m:
        raise SystemExit("Unable to read `version: !ver ...` from xu.xun")
    return m.group(1)


def find_xu_compiler() -> str:
    env_xu = os.environ.get("XU")
    if env_xu and Path(env_xu).is_file():
        return env_xu
    local_xu = ROOT.parent / "xu" / "bin" / ("xu.exe" if platform.system() == "Windows" else "xu")
    if local_xu.is_file():
        return str(local_xu)
    which_xu = shutil.which("xu")
    if which_xu:
        return which_xu
    raise SystemExit("Xu compiler not found; set XU or add xu to PATH")


def xu_build_env() -> dict[str, str]:
    env = os.environ.copy()
    local_xu_root = ROOT.parent / "xu"
    if local_xu_root.is_dir() and "XU_ROOT" not in env:
        env["XU_ROOT"] = str(local_xu_root)
        env["XU_STDLIB_ROOT"] = str(local_xu_root / "src")
        env["XUPATH"] = str(local_xu_root / "src")
    return env


def ensure_binary(target: str, explicit_bin: Path | None) -> Path:
    if explicit_bin is not None:
        if not explicit_bin.is_file():
            raise SystemExit(f"Specified binary does not exist: {explicit_bin}")
        return explicit_bin
    _, rel_out = TARGET_BINS[target]
    out_path = ROOT / rel_out
    if target == host_target() and (ROOT / "build" / ("horizon.exe" if target.startswith("windows-") else "horizon")).is_file():
        return ROOT / "build" / ("horizon.exe" if target.startswith("windows-") else "horizon")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    xu_bin = find_xu_compiler()
    subprocess.run([xu_bin, "build", f"--target={target}", ".", "-o", str(out_path)], cwd=ROOT, env=xu_build_env(), check=True)
    return out_path


BUNDLE_FONTS = False


def copy_assets(dest_assets: Path, bundle_fonts: bool | None = None) -> None:
    if dest_assets.exists():
        shutil.rmtree(dest_assets)
    dest_assets.mkdir(parents=True, exist_ok=True)
    src_assets = ROOT / "assets"
    logo = src_assets / "logo.png"
    if logo.is_file():
        shutil.copy2(logo, dest_assets / "logo.png")
    use_bundle = BUNDLE_FONTS if bundle_fonts is None else bundle_fonts
    if not use_bundle:
        return
    xu_assets_root = Path(os.environ.get("XU_ASSETS_ROOT", str(ROOT.parent / "assets" if (ROOT.parent / "assets").is_dir() else ROOT.parent / "xu-assets")))
    for item in ("font.ttf", "mono.ttf", "cjk.ttf", "icons.ttf", "FONT_LICENSE.txt"):
        p = xu_assets_root / "fonts" / item
        if not p.is_file():
            p = src_assets / item
        if p.is_file():
            shutil.copy2(p, dest_assets / item)


def read_xu_version() -> str:
    text = (ROOT / "xu.xun").read_text(encoding="utf-8")
    m = re.search(r"^xu:\s*!ver\s+([^\s]+)$", text, re.MULTILINE)
    if not m:
        raise SystemExit("Unable to read `xu: !ver ...` from xu.xun")
    return m.group(1)


def archive_name_for_target(version: str, target: str) -> str:
    ext = "zip" if target.startswith("windows-") else "tar.gz"
    return f"horizon-{version}-{target}.{ext}"


def macos_app_archive_name(version: str, target: str) -> str:
    return f"horizon-{version}-{target}-app.tar.gz"


def windows_installer_name(version: str, target: str) -> str:
    return f"Horizon-{version}-{target}-setup.exe"


def set_pe_gui_subsystem(exe_path: Path) -> None:
    """Switch a PE32/PE32+ GUI executable from WINDOWS_CUI (3) to WINDOWS_GUI (2)."""
    buf = bytearray(exe_path.read_bytes())
    if len(buf) < 0x40 or buf[:2] != b"MZ":
        raise SystemExit(f"Not a valid PE/MZ executable: {exe_path}")
    pe_off = int.from_bytes(buf[0x3C:0x40], "little")
    if pe_off + 24 + 70 > len(buf) or buf[pe_off:pe_off + 4] != b"PE\x00\x00":
        raise SystemExit(f"Invalid PE header in {exe_path}")
    opt_off = pe_off + 24
    magic = int.from_bytes(buf[opt_off:opt_off + 2], "little")
    if magic not in (0x10B, 0x20B):
        raise SystemExit(f"Unsupported PE optional header magic {hex(magic)} in {exe_path}")
    buf[opt_off + 64:opt_off + 68] = b"\x00\x00\x00\x00"
    buf[opt_off + 68:opt_off + 70] = (2).to_bytes(2, "little")
    exe_path.write_bytes(bytes(buf))


def verify_pe_xupack_installer(setup_exe: Path, target: str, xu_bin: str, env: dict[str, str]) -> None:
    if not setup_exe.is_file() or setup_exe.stat().st_size <= 0:
        raise SystemExit(f"Expected Windows installer not produced: {setup_exe}")
    data = setup_exe.read_bytes()
    if len(data) < 0x80 or data[:2] != b"MZ":
        raise SystemExit(f"Windows installer is not a valid PE/MZ executable: {setup_exe}")
    pe_off = int.from_bytes(data[0x3C:0x40], "little")
    if pe_off + 6 > len(data) or data[pe_off:pe_off + 4] != b"PE\x00\x00":
        raise SystemExit(f"Invalid PE header in Windows installer: {setup_exe}")
    machine = int.from_bytes(data[pe_off + 4:pe_off + 6], "little")
    exp_machine = 0xAA64 if target == "windows-arm64" else 0x8664
    if machine != exp_machine:
        raise SystemExit(f"Unexpected PE machine {hex(machine)} for {target} (expected {hex(exp_machine)}) in {setup_exe}")
    if not data.endswith(b"XUPACK02"):
        raise SystemExit(f"Windows installer missing XUPACK02 trailer: {setup_exe}")
    res = subprocess.run(
        [xu_bin, "setup", "inspect", str(setup_exe.resolve()), "--verify", "--json"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise SystemExit(
            f"xu setup inspect --verify failed (rc={res.returncode}) for {setup_exe}:\n"
            f"{res.stdout}\n{res.stderr}"
        )
    stdout = res.stdout.strip()
    if stdout.startswith("{"):
        info = json.loads(stdout)
        verify_msg = str(info.get("verify", ""))
        if not verify_msg.startswith("OK"):
            raise SystemExit(f"xu setup inspect verification failed for {setup_exe}: {verify_msg!r}")


def build_windows_installer(
    out_dir: Path,
    target: str,
    version: str,
    stage_dir: Path,
    make_archive: bool,
    stub_path: Path | None = None,
) -> Path:
    """Pack a single-file Windows XUPACK02 installer via `xu setup pack`."""
    xu_bin = find_xu_compiler()
    env = xu_build_env()
    setup_exe = (out_dir / windows_installer_name(version, target)).resolve()
    cmd = [
        xu_bin, "setup", "pack", str((ROOT / "setup.xun").resolve()),
        "--version", version,
        "--target", target,
        "--format", "exe",
        "--source", str(stage_dir.resolve()),
        "--icon", str((ROOT / "assets" / "logo.png").resolve()),
        "--license", str((ROOT / "LICENSE").resolve()),
        "--path-dir", "",
        "--bin", "horizon.exe",
        "-o", str(setup_exe),
    ]
    if stub_path is not None:
        cmd.extend(["--stub", str(stub_path.resolve())])
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)
    verify_pe_xupack_installer(setup_exe, target, xu_bin, env)
    if make_archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", setup_exe)
    print(f"PASS: Created Windows XUPACK02 installer {setup_exe.name}")
    return setup_exe


def file_sha256(artifact: Path) -> str:
    h = hashlib.sha256()
    with artifact.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def write_sha256_entry(sums_file: Path, artifact: Path) -> None:
    digest = file_sha256(artifact)
    entries: dict[str, str] = {}
    if sums_file.is_file():
        for line in sums_file.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                entries[parts[1].lstrip("*")] = parts[0]
    entries[artifact.name] = digest
    lines = [f"{entries[k]}  {k}" for k in sorted(entries)]
    sums_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ensure_macos_icon(dest_icns: Path) -> bool:
    svg = ROOT / "site/assets/horizon_mark.svg"
    rsvg = shutil.which("rsvg-convert")
    if rsvg and svg.is_file():
        chunks = bytearray()
        with tempfile.TemporaryDirectory(prefix="horizon-icns-") as tmp:
            for size, ostype in ICNS_PNG_TYPES:
                p = Path(tmp) / f"icon_{size}.png"
                subprocess.run([rsvg, "-w", str(size), "-h", str(size), str(svg), "-o", str(p)], check=True)
                data = p.read_bytes()
                chunks += ostype + struct.pack(">I", 8 + len(data)) + data
        dest_icns.parent.mkdir(parents=True, exist_ok=True)
        dest_icns.write_bytes(b"icns" + struct.pack(">I", 8 + len(chunks)) + bytes(chunks))
        return True
    fallback = ROOT / "assets/Horizon.icns"
    if fallback.is_file():
        dest_icns.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fallback, dest_icns)
        return True
    return False


def ensure_windows_icon(dest_ico: Path) -> bool:
    svg = ROOT / "site/assets/horizon_mark.svg"
    rsvg = shutil.which("rsvg-convert")
    if rsvg and svg.is_file():
        images: list[tuple[int, bytes]] = []
        with tempfile.TemporaryDirectory(prefix="horizon-ico-") as tmp:
            for size in ICO_SIZES:
                p = Path(tmp) / f"icon_{size}.png"
                subprocess.run([rsvg, "-w", str(size), "-h", str(size), str(svg), "-o", str(p)], check=True)
                images.append((size, p.read_bytes()))
        header = struct.pack("<HHH", 0, 1, len(images))
        entries = bytearray()
        payload = bytearray()
        offset = 6 + 16 * len(images)
        for size, data in images:
            dim = 0 if size >= 256 else size
            entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
            payload += data
            offset += len(data)
        dest_ico.parent.mkdir(parents=True, exist_ok=True)
        dest_ico.write_bytes(header + bytes(entries) + bytes(payload))
        return True
    fallback = ROOT / "assets/Horizon.ico"
    if fallback.is_file():
        dest_ico.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fallback, dest_ico)
        return True
    return False


def build_macos_app(out_dir: Path, target: str, version: str, bin_path: Path, make_archive: bool, keep_app: Path | None = None) -> Path:
    app_dir = out_dir / "Horizon.app"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    contents = app_dir / "Contents"
    macos_dir = contents / "MacOS"
    res_dir = contents / "Resources"
    macos_dir.mkdir(parents=True, exist_ok=True)
    res_dir.mkdir(parents=True, exist_ok=True)

    dst_bin = macos_dir / "horizon"
    shutil.copy2(bin_path, dst_bin)
    dst_bin.chmod(0o755)
    copy_assets(res_dir / "assets")
    icon_entry = ""
    if ensure_macos_icon(res_dir / "Horizon.icns"):
        icon_entry = "    <key>CFBundleIconFile</key>\n    <string>Horizon</string>\n"

    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>Horizon</string>
    <key>CFBundleExecutable</key>
    <string>horizon</string>
{icon_entry}    <key>CFBundleIdentifier</key>
    <string>org.xulang.horizon</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>Horizon</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>{version}</string>
    <key>CFBundleVersion</key>
    <string>{version}</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
"""
    (contents / "Info.plist").write_text(plist, encoding="utf-8")
    if platform.system() == "Darwin" and shutil.which("codesign"):
        subprocess.run(["codesign", "--force", "--sign", "-", "--deep", str(app_dir)], check=True)
    if keep_app is not None:
        if keep_app.exists():
            shutil.rmtree(keep_app)
        keep_app.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(app_dir, keep_app, symlinks=True)
    print(f"PASS: Built macOS app bundle at {app_dir}")
    sums_file = out_dir / "SHA256SUMS.txt"
    if make_archive:
        arch = out_dir / macos_app_archive_name(version, target)
        with tarfile.open(arch, "w:gz") as tf:
            tf.add(app_dir, arcname=app_dir.name)
        write_sha256_entry(sums_file, arch)
        print(f"PASS: Created app bundle archive {arch} (checksum recorded in {sums_file})")
    if platform.system() == "Darwin" and shutil.which("hdiutil"):
        with tempfile.TemporaryDirectory(prefix="horizon-dmg-") as tmp:
            stage = Path(tmp) / "dmg"
            stage.mkdir(parents=True, exist_ok=True)
            shutil.copytree(app_dir, stage / "Horizon.app", symlinks=True)
            (stage / "Applications").symlink_to("/Applications")
            dmg = out_dir / f"Horizon-{version}-{target}.dmg"
            if dmg.exists():
                dmg.unlink()
            subprocess.run(["hdiutil", "create", "-volname", "Horizon", "-srcfolder", str(stage), "-ov", "-format", "UDZO", str(dmg)], check=True, stdout=subprocess.DEVNULL)
            if make_archive:
                write_sha256_entry(sums_file, dmg)
            print(f"PASS: Created {dmg.name}")
    if platform.system() == "Darwin" and shutil.which("pkgbuild"):
        pkg = out_dir / f"Horizon-{version}-{target}.pkg"
        if pkg.exists():
            pkg.unlink()
        subprocess.run(["pkgbuild", "--component", str(app_dir), "--install-location", "/Applications", "--identifier", "org.xulang.horizon", "--version", version, str(pkg)], check=True, stdout=subprocess.DEVNULL)
        if make_archive:
            write_sha256_entry(sums_file, pkg)
        print(f"PASS: Created {pkg.name}")
    return app_dir


def build_portable_dist(out_dir: Path, target: str, version: str, bin_path: Path, make_archive: bool) -> Path:
    bin_name, _ = TARGET_BINS[target]
    stage = out_dir / f"horizon-{version}-{target}"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)

    dst_bin = stage / bin_name
    shutil.copy2(bin_path, dst_bin)
    if target.startswith("windows-"):
        set_pe_gui_subsystem(dst_bin)
    else:
        dst_bin.chmod(0o755)

    copy_assets(stage / "assets")
    for doc in ("LICENSE", "README.md", "README.zh-CN.md", "ARCHITECTURE.md", "REFERENCES.md"):
        p = ROOT / doc
        if p.is_file():
            shutil.copy2(p, stage / doc)
    if target.startswith("windows-"):
        ensure_windows_icon(stage / "Horizon.ico")
    if target.startswith("xuos-"):
        shutil.copy2(ROOT / "manifest.xun", stage / "manifest.xun")
    if target.startswith("linux-"):
        svg = ROOT / "site/assets/horizon_mark.svg"
        if svg.is_file():
            shutil.copy2(svg, stage / "horizon.svg")
        desktop = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Horizon\n"
            "GenericName=Web Browser\n"
            "Comment=Standalone Pure-Xu Web Browser & Engine\n"
            "Exec=horizon %U\n"
            "Icon=horizon\n"
            "Terminal=false\n"
            "Categories=Network;WebBrowser;\n"
        )
        (stage / "horizon.desktop").write_text(desktop, encoding="utf-8")
        inst = """#!/bin/sh
set -eu
SRC_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
APP_DIR="$HOME/.local/opt/horizon"
BIN_DIR="$HOME/.local/bin"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
APPS_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR" "$BIN_DIR" "$ICON_DIR" "$APPS_DIR"
rm -rf "$APP_DIR"/*
cp -R "$SRC_DIR"/* "$APP_DIR/"
ln -sf "$APP_DIR/horizon" "$BIN_DIR/horizon"
[ -f "$APP_DIR/horizon.svg" ] && cp "$APP_DIR/horizon.svg" "$ICON_DIR/horizon.svg" || true
sed "s|^Exec=.*|Exec=$APP_DIR/horizon %U|" "$APP_DIR/horizon.desktop" > "$APPS_DIR/horizon.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" || true
echo "Installed Horizon to $APP_DIR"
"""
        inst_p = stage / "install-desktop.sh"
        inst_p.write_text(inst, encoding="utf-8")
        inst_p.chmod(0o755)

    print(f"PASS: Staged portable package at {stage}")
    if make_archive:
        sums_file = out_dir / "SHA256SUMS.txt"
        if target.startswith("windows-"):
            arch = out_dir / f"horizon-{version}-{target}.zip"
            with zipfile.ZipFile(arch, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for p in sorted(stage.rglob("*")):
                    if p.is_file():
                        zf.write(p, p.relative_to(out_dir))
        else:
            arch = out_dir / f"horizon-{version}-{target}.tar.gz"
            with tarfile.open(arch, "w:gz") as tf:
                tf.add(stage, arcname=stage.name)
        write_sha256_entry(sums_file, arch)
        print(f"PASS: Created archive {arch} (checksum recorded in {sums_file})")
    return stage


def _write_ar_archive(out_path: Path, members: list[tuple[str, bytes]]) -> None:
    chunks = [b"!<arch>\n"]
    for name, data in members:
        header = f"{name:<16}{0:<12}{0:<6}{0:<6}{0o100644:<8o}{len(data):<10}`\n".encode("ascii")
        chunks.append(header)
        chunks.append(data)
        if len(data) % 2 == 1:
            chunks.append(b"\n")
    out_path.write_bytes(b"".join(chunks))


def _tar_gz_root_dir(src_dir: Path, skip_top: set[str] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tf:
        for p in sorted(src_dir.rglob("*")):
            rel = p.relative_to(src_dir)
            if skip_top and rel.parts[0] in skip_top:
                continue
            arc = "./" + rel.as_posix()
            st = p.lstat()
            ti = tarfile.TarInfo(name=arc)
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.mtime = 0
            if p.is_symlink():
                ti.type = tarfile.SYMTYPE
                ti.linkname = os.readlink(p)
                ti.mode = 0o777
                tf.addfile(ti)
            elif p.is_dir():
                ti.type = tarfile.DIRTYPE
                ti.mode = 0o755
                tf.addfile(ti)
            elif p.is_file():
                data = p.read_bytes()
                ti.type = tarfile.REGTYPE
                ti.size = len(data)
                ti.mode = 0o755 if (st.st_mode & 0o111) else 0o644
                tf.addfile(ti, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as gz:
        gz.write(buf.getvalue())
    return out.getvalue()


def _populate_linux_fhs(stage_dir: Path, pkg_root: Path) -> None:
    if pkg_root.exists():
        shutil.rmtree(pkg_root)
    lib_dir = pkg_root / "usr/lib/horizon"
    usr_bin = pkg_root / "usr/bin"
    apps_dir = pkg_root / "usr/share/applications"
    icon_svg_dir = pkg_root / "usr/share/icons/hicolor/scalable/apps"
    icon_png_dir = pkg_root / "usr/share/icons/hicolor/256x256/apps"
    doc_dir = pkg_root / "usr/share/doc/horizon"
    for d in (lib_dir, usr_bin, apps_dir, icon_svg_dir, icon_png_dir, doc_dir):
        d.mkdir(parents=True, exist_ok=True)
    dst_bin = lib_dir / "horizon"
    shutil.copy2(stage_dir / "horizon", dst_bin)
    dst_bin.chmod(0o755)
    (usr_bin / "horizon").symlink_to("../lib/horizon/horizon")
    if (stage_dir / "assets").is_dir():
        shutil.copytree(stage_dir / "assets", lib_dir / "assets")
    svg = ROOT / "site/assets/horizon_mark.svg"
    if svg.is_file():
        shutil.copy2(svg, icon_svg_dir / "org.xulang.horizon.svg")
    png = ROOT / "assets/logo.png"
    if png.is_file():
        shutil.copy2(png, icon_png_dir / "org.xulang.horizon.png")
    desktop = (
        "[Desktop Entry]\nType=Application\nName=Horizon\nGenericName=Web Browser\n"
        "Comment=Standalone Pure-Xu Web Browser & Engine\n"
        "Exec=/usr/bin/horizon %U\nIcon=org.xulang.horizon\nTerminal=false\n"
        "Categories=Network;WebBrowser;\n"
    )
    (apps_dir / "org.xulang.horizon.desktop").write_text(desktop, encoding="utf-8")
    for doc in ("LICENSE", "README.md", "README.zh-CN.md", "ARCHITECTURE.md", "REFERENCES.md"):
        p = ROOT / doc
        if p.is_file():
            shutil.copy2(p, doc_dir / doc)


def build_linux_installer(out_dir: Path, target: str, version: str, stage_dir: Path, make_archive: bool) -> Path:
    xu_bin = find_xu_compiler()
    env = xu_build_env()
    setup_bin = (out_dir / f"Horizon-{version}-{target}-setup").resolve()
    with tempfile.TemporaryDirectory(prefix="horizon-linux-setup-") as tmp:
        payload_dir = Path(tmp) / "payload"
        shutil.copytree(stage_dir, payload_dir, ignore=shutil.ignore_patterns("install-desktop.sh", "horizon.desktop"))
        subprocess.run([
            xu_bin, "setup", "pack", str((ROOT / "setup.xun").resolve()),
            "--version", version, "--target", target, "--format", "bin",
            "--source", str(payload_dir.resolve()),
            "--icon", str((ROOT / "assets/logo.png").resolve()),
            "--license", str((ROOT / "LICENSE").resolve()),
            "--path-dir", "", "--bin", "horizon",
            "-o", str(setup_bin),
        ], cwd=ROOT, env=env, check=True)
    setup_bin.chmod(0o755)
    res = subprocess.run([xu_bin, "setup", "inspect", str(setup_bin), "--verify", "--json"], cwd=ROOT, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"xu setup inspect --verify failed:\n{res.stdout}\n{res.stderr}")
    if make_archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", setup_bin)
    print(f"PASS: Created Linux installer {setup_bin.name}")
    return setup_bin


def build_deb(out_dir: Path, target: str, version: str, stage_dir: Path, make_archive: bool) -> Path:
    deb_arch, _ = LINUX_ARCH_MAP[target]
    deb_path = out_dir / f"horizon_{version}_{deb_arch}.deb"
    with tempfile.TemporaryDirectory(prefix="horizon-deb-") as tmp:
        pkg_root = Path(tmp) / "pkg"
        _populate_linux_fhs(stage_dir, pkg_root)
        total_bytes = sum(p.stat().st_size for p in pkg_root.rglob("*") if p.is_file() and not p.is_symlink())
        installed_kb = max(1, (total_bytes + 1023) // 1024)
        debian_dir = pkg_root / "DEBIAN"
        debian_dir.mkdir(parents=True, exist_ok=True)
        control = (
            "Package: horizon\n"
            f"Version: {version}\n"
            "Section: web\n"
            "Priority: optional\n"
            f"Architecture: {deb_arch}\n"
            f"Installed-Size: {installed_kb}\n"
            "Recommends: xu-assets\n"
            "Maintainer: Xu Language Project <nouoxu@gmail.com>\n"
            "Homepage: https://horizon.xulang.org\n"
            "Description: Standalone Pure-Xu Web Browser & Embeddable WebView Engine\n"
            " Lightweight native web browser built in pure Xu with HTML5/CSS/JS,\n"
            " WebAssembly, WebGL2 software rasterization, and sandboxed MV3 extensions.\n"
        )
        (debian_dir / "control").write_text(control, encoding="utf-8")
        if shutil.which("dpkg-deb"):
            subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(pkg_root), str(deb_path)], check=True)
        else:
            ctrl_tgz = _tar_gz_root_dir(debian_dir)
            data_tgz = _tar_gz_root_dir(pkg_root, skip_top={"DEBIAN"})
            _write_ar_archive(deb_path, [
                ("debian-binary", b"2.0\n"),
                ("control.tar.gz", ctrl_tgz),
                ("data.tar.gz", data_tgz),
            ])
    if make_archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", deb_path)
    print(f"PASS: Created Debian package {deb_path.name}")
    return deb_path


def build_rpm(out_dir: Path, target: str, version: str, stage_dir: Path, make_archive: bool) -> Path:
    if not shutil.which("rpmbuild"):
        raise SystemExit("rpmbuild not found; install rpm package first")
    _, rpm_arch = LINUX_ARCH_MAP[target]
    rpm_path = out_dir / f"horizon-{version}-1.{rpm_arch}.rpm"
    with tempfile.TemporaryDirectory(prefix="horizon-rpm-") as tmp:
        topdir = Path(tmp) / "rpmbuild"
        for sub in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (topdir / sub).mkdir(parents=True, exist_ok=True)
        pkg_root = topdir / "SOURCES/root"
        _populate_linux_fhs(stage_dir, pkg_root)
        file_lines = ["/" + p.relative_to(pkg_root).as_posix() for p in sorted(pkg_root.rglob("*")) if p.is_file() or p.is_symlink()]
        spec_lines = [
            "%global debug_package %{nil}",
            "%define __os_install_post %{nil}",
            "%define _binaries_in_noarch_packages_terminate_build 0",
            "AutoReqProv: no",
            "Name: horizon",
            f"Version: {version}",
            "Release: 1",
            "Summary: Standalone Pure-Xu Web Browser & Embeddable WebView Engine",
            "License: MIT",
            "URL: https://horizon.xulang.org",
            "Recommends: xu-assets",
            "",
            "%description",
            "Lightweight native web browser built in pure Xu with HTML5/CSS/JS,",
            "WebAssembly, WebGL2 software rasterization, and sandboxed MV3 extensions.",
            "",
            "%install",
            f"cp -a {pkg_root}/. %{{buildroot}}/",
            "",
            "%files",
            "%dir /usr/lib/horizon",
            "%dir /usr/share/doc/horizon",
            *file_lines,
        ]
        spec_path = topdir / "SPECS/horizon.spec"
        spec_path.write_text("\n".join(spec_lines) + "\n", encoding="utf-8")
        subprocess.run(
            ["rpmbuild", "--define", f"_topdir {topdir}", "--target", f"{rpm_arch}-linux", "-bb", str(spec_path)],
            check=True,
        )
        built = sorted((topdir / "RPMS").rglob("*.rpm"))
        if not built:
            raise SystemExit("rpmbuild produced no .rpm output")
        shutil.copy2(built[0], rpm_path)
    if make_archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", rpm_path)
    print(f"PASS: Created RPM package {rpm_path.name}")
    return rpm_path


def assemble_release(
    staged_dir: Path,
    out_dir: Path,
    tag: str,
    commit: str,
    receipt_path: Path | None,
    custom_notes_path: Path | None,
    expected_targets: list[str],
) -> None:
    if not staged_dir.is_dir():
        raise SystemExit(f"Staged directory does not exist: {staged_dir}")
    version = read_horizon_version()
    xu_ver = read_xu_version()
    for t in expected_targets:
        if t not in TARGET_BINS:
            raise SystemExit(f"Unknown target in --expected-targets: {t!r}")

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    discovered: dict[str, Path] = {}
    for p in sorted(staged_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        if p.name.endswith((".tar.gz", ".zip", ".dmg", ".pkg", ".deb", ".rpm", "-setup.exe", "-setup")):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", p.name):
                raise SystemExit(f"Unsafe archive name: {p.name!r}")
            if p.stat().st_size <= 0:
                raise SystemExit(f"Empty archive file: {p}")
            if p.name in discovered:
                raise SystemExit(f"Duplicate staged archive: {p.name}")
            discovered[p.name] = p

    expected_archives: list[tuple[str, str]] = []
    for t in expected_targets:
        expected_archives.append((TARGET_LABELS[t], archive_name_for_target(version, t)))
        if t.startswith("macos-"):
            expected_archives.append((f"{TARGET_LABELS[t]} App Bundle", macos_app_archive_name(version, t)))
            expected_archives.append((f"{TARGET_LABELS[t]} DMG", f"Horizon-{version}-{t}.dmg"))
            expected_archives.append((f"{TARGET_LABELS[t]} PKG", f"Horizon-{version}-{t}.pkg"))
        elif t.startswith("windows-"):
            expected_archives.append((f"{TARGET_LABELS[t]} Installer", windows_installer_name(version, t)))
        elif t.startswith("linux-"):
            deb_arch, rpm_arch = LINUX_ARCH_MAP[t]
            expected_archives.append((f"{TARGET_LABELS[t]} Setup Installer", f"Horizon-{version}-{t}-setup"))
            expected_archives.append((f"{TARGET_LABELS[t]} Debian Package", f"horizon_{version}_{deb_arch}.deb"))
            expected_archives.append((f"{TARGET_LABELS[t]} RPM Package", f"horizon-{version}-1.{rpm_arch}.rpm"))

    missing = [name for _, name in expected_archives if name not in discovered]
    if missing:
        raise SystemExit(f"Missing expected release archive(s): {', '.join(missing)}")

    archive_paths: list[Path] = []
    for name in sorted(discovered):
        dst = out_dir / name
        shutil.copy2(discovered[name], dst)
        archive_paths.append(dst)

    sums_file = out_dir / "SHA256SUMS.txt"
    sum_lines = [f"{file_sha256(p)}  {p.name}" for p in archive_paths]
    sums_file.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    notes_lines = [
        f"# Horizon {tag}",
        "",
        f"- **Horizon version**: `{version}`",
        f"- **Pinned Xu SDK**: `v{xu_ver}`",
        f"- **Source commit**: `{commit}`",
        "",
    ]
    if custom_notes_path is not None and custom_notes_path.is_file():
        custom = custom_notes_path.read_text(encoding="utf-8").strip()
        if custom:
            notes_lines += ["## Highlights", "", custom, ""]

    notes_lines += [
        "## Platform & Architecture Artifacts",
        "",
        "| Platform / Architecture | Archive | SHA-256 |",
        "| --- | --- | --- |",
    ]
    for label, name in expected_archives:
        digest = file_sha256(out_dir / name)
        notes_lines.append(f"| {label} | `{name}` | `{digest}` |")

    notes_lines += [
        "",
        "## Checksum Verification",
        "",
        "```sh",
        "shasum -a 256 -c SHA256SUMS.txt   # macOS",
        "sha256sum -c SHA256SUMS.txt       # Linux",
        "```",
        "",
    ]
    notes_file = out_dir / "RELEASE_NOTES.md"
    notes_file.write_text("\n".join(notes_lines), encoding="utf-8")

    assets_meta: dict[str, dict[str, object]] = {}
    for p in sorted(out_dir.iterdir()):
        if p.name == "RELEASE_NOTES.md" or not p.is_file():
            continue
        assets_meta[p.name] = {"size": p.stat().st_size, "sha256": file_sha256(p)}

    if receipt_path is not None:
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt = {
            "tag": tag,
            "version": version,
            "source_commit": commit,
            "assets": assets_meta,
        }
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"PASS: Assembled {len(archive_paths)} archive(s) and SHA256SUMS.txt in {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="host", help="Target name or 'host'")
    parser.add_argument("--bin", type=Path, default=None, help="Path to prebuilt binary")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "build" / "dist", help="Output distribution directory")
    parser.add_argument("--macos-app", action="store_true", help="Build Horizon.app, .dmg, .pkg, and -app.tar.gz")
    parser.add_argument("--install-app", type=Path, default=None, help="Optional local path to preserve Horizon.app copy")
    parser.add_argument("--windows-installer", action="store_true", help="Build Windows XUPACK02 setup.exe installer via xu setup pack")
    parser.add_argument("--linux-installer", action="store_true", help="Build single-file Linux XUPACK02 setup installer via xu setup pack")
    parser.add_argument("--deb", action="store_true", help="Build Linux Debian (.deb) package")
    parser.add_argument("--rpm", action="store_true", help="Build Linux RPM (.rpm) package")
    parser.add_argument("--linux-packages", action="store_true", help="Build Linux setup installer, .deb, and .rpm")
    parser.add_argument("--stub", type=Path, default=None, help="Optional explicit xu-setup stub path for --windows-installer")
    parser.add_argument("--archive", action="store_true", help="Create .tar.gz/.zip archive and SHA256SUMS.txt")
    parser.add_argument("--assemble", action="store_true", help="Assemble staged release archives, SHA256SUMS.txt, notes, and receipt")
    parser.add_argument("--staged-dir", type=Path, default=None, help="Input directory containing staged release archives")
    parser.add_argument("--tag", default=None, help="Release tag (e.g. v0.2.0)")
    parser.add_argument("--commit", default="", help="Source commit SHA for release receipt")
    parser.add_argument("--receipt", type=Path, default=None, help="Output path for JSON validation receipt")
    parser.add_argument("--custom-notes", type=Path, default=None, help="Optional Markdown file with custom release highlights")
    parser.add_argument("--expected-targets", nargs="+", default=None, help="Target list to verify during --assemble")
    parser.add_argument("--bundle-fonts", action="store_true", help="Bundle shared fonts from assets (default: rely on shared assets install)")
    args = parser.parse_args()
    global BUNDLE_FONTS
    BUNDLE_FONTS = bool(args.bundle_fonts)

    if args.assemble:
        if args.staged_dir is None:
            raise SystemExit("--assemble requires --staged-dir")
        version = read_horizon_version()
        tag = args.tag or f"v{version}"
        expected: list[str] = []
        if args.expected_targets:
            for item in args.expected_targets:
                for tok in item.split(","):
                    tok = tok.strip()
                    if tok:
                        expected.append(tok)
        else:
            expected = list(TARGET_BINS.keys())
        assemble_release(
            staged_dir=args.staged_dir.resolve(),
            out_dir=args.out_dir.resolve(),
            tag=tag,
            commit=args.commit.strip(),
            receipt_path=args.receipt.resolve() if args.receipt else None,
            custom_notes_path=args.custom_notes.resolve() if args.custom_notes else None,
            expected_targets=expected,
        )
        return 0

    target = host_target() if args.target == "host" else args.target
    if target not in TARGET_BINS:
        raise SystemExit(f"Unknown target {target!r}; choose from {', '.join(sorted(TARGET_BINS))}")

    version = read_horizon_version()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = ensure_binary(target, args.bin.resolve() if args.bin else None)

    stage_dir = build_portable_dist(out_dir, target, version, bin_path, args.archive)
    if args.macos_app:
        if not target.startswith("macos-"):
            raise SystemExit("--macos-app requires a macos-* target")
        build_macos_app(out_dir, target, version, bin_path, args.archive, args.install_app.resolve() if args.install_app else None)
    if args.windows_installer:
        if not target.startswith("windows-"):
            raise SystemExit("--windows-installer requires a windows-* target")
        build_windows_installer(
            out_dir,
            target,
            version,
            stage_dir,
            args.archive,
            stub_path=args.stub.resolve() if args.stub else None,
        )
    if target.startswith("linux-"):
        if args.linux_installer or args.linux_packages:
            build_linux_installer(out_dir, target, version, stage_dir, args.archive)
        if args.deb or args.linux_packages:
            build_deb(out_dir, target, version, stage_dir, args.archive)
        if args.rpm or args.linux_packages:
            build_rpm(out_dir, target, version, stage_dir, args.archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
