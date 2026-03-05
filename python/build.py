"""
Build a single-file Windows executable (or platform-native binary).

Usage:
    python build.py [--clean] [--no-upx]

Output:
    dist/ImportMedia.exe          (Windows)
    dist/ImportMedia-macos        (macOS)
    dist/ImportMedia-linux        (Linux)

Windows specifics:
  - Embeds VERSIONINFO resource (visible in Explorer file properties)
  - Sets app manifest for DPI-awareness (crisp on HiDPI/125%/150% displays)
  - Requests user-level execution (no UAC prompt)
  - Optional UPX compression (~40% smaller executable)
  - Single .exe, no installer required
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT     = Path(__file__).parent
DIST     = ROOT / "dist"
BUILD    = ROOT / "build"
SRC      = ROOT / "src"
ENTRY    = SRC / "importmedia" / "__main__.py"
RES      = ROOT / "resources"
APP_NAME = "ImportMedia"
VERSION  = "0.1.0"
VERSION_TUPLE = tuple(int(x) for x in VERSION.split(".")) + (0,)


def clean() -> None:
    for d in (DIST, BUILD):
        if d.exists():
            shutil.rmtree(d)
            print(f"  removed {d}")


def run(cmd: list, **kwargs) -> None:
    print("  $", " ".join(str(c) for c in cmd))
    result = subprocess.run(cmd, **kwargs)
    if result.returncode != 0:
        sys.exit(result.returncode)


def write_version_file(path: Path) -> None:
    v = VERSION_TUPLE
    path.write_text(textwrap.dedent(f"""\
        VSVersionInfo(
          ffi=FixedFileInfo(
            filevers={v},
            prodvers={v},
            mask=0x3f, flags=0x0, OS=0x40004,
            fileType=0x1, subtype=0x0, date=(0, 0)
          ),
          kids=[
            StringFileInfo([
              StringTable(u'040904B0', [
                StringStruct(u'CompanyName',      u'samander'),
                StringStruct(u'FileDescription',  u'ImportMedia media import tool'),
                StringStruct(u'FileVersion',      u'{VERSION}'),
                StringStruct(u'InternalName',     u'ImportMedia'),
                StringStruct(u'LegalCopyright',   u'MIT License'),
                StringStruct(u'OriginalFilename', u'ImportMedia.exe'),
                StringStruct(u'ProductName',      u'ImportMedia'),
                StringStruct(u'ProductVersion',   u'{VERSION}')])
            ]),
            VarFileInfo([VarStruct(u'Translation', [0x0409, 1200])])
          ]
        )
    """))


def write_manifest(path: Path) -> None:
    path.write_text(textwrap.dedent("""\
        <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
          <assemblyIdentity type="win32" name="ImportMedia" version="1.0.0.0"/>
          <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
            <security><requestedPrivileges>
              <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
            </requestedPrivileges></security>
          </trustInfo>
          <application xmlns="urn:schemas-microsoft-com:asm.v3">
            <windowsSettings>
              <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness>
              <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">True/PM</dpiAware>
            </windowsSettings>
          </application>
          <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1">
            <application>
              <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
            </application>
          </compatibility>
        </assembly>
    """))


def write_spec(system: str, version_file, manifest_file, use_upx: bool) -> Path:
    ctk_datas = ""  # customtkinter removed — no data files needed

    icon_map  = {"Windows": "icon.ico", "Darwin": "icon.icns", "Linux": "icon.png"}
    icon_file = RES / icon_map.get(system, "icon.ico")
    icon_arg  = f"r'{icon_file}'" if icon_file.exists() else "None"
    name      = APP_NAME if system == "Windows" else f"{APP_NAME}-{system.lower()}"
    ver_arg   = f"r'{version_file}'" if version_file else "None"
    man_arg   = f"r'{manifest_file}'" if manifest_file else "None"

    spec = textwrap.dedent(f"""\
        # -*- mode: python ; coding: utf-8 -*-
        block_cipher = None
        a = Analysis(
            [r'{ENTRY}'],
            pathex=[r'{SRC}'],
            binaries=[],
            datas=[{ctk_datas}],
            hiddenimports=[
                'PIL._tkinter_finder',
                'PIL.Image', 'PIL.ImageTk',
                'platformdirs',
                'winreg',          # Windows dark mode detection
            ],
            hookspath=[], hooksconfig={{}}, runtime_hooks=[],
            excludes=[
                'matplotlib','numpy','scipy','pandas','IPython','pytest',
                'customtkinter',   # fully removed from runtime
            ],
            cipher=block_cipher, noarchive=False,
        )
        pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
        exe = EXE(
            pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
            name='{name}',
            debug=False, bootloader_ignore_signals=False,
            strip=False, upx={str(use_upx)}, upx_exclude=[],
            runtime_tmpdir=None, console=False,
            disable_windowed_traceback=False, argv_emulation=False,
            target_arch=None, codesign_identity=None, entitlements_file=None,
            icon={icon_arg}, version={ver_arg}, manifest={man_arg},
        )
    """)
    spec_path = ROOT / f"{APP_NAME}.spec"
    spec_path.write_text(spec)
    return spec_path


def build(use_upx: bool = True) -> None:
    system = platform.system()
    print(f"\n{'='*55}\n  Building {APP_NAME} v{VERSION} for {system}\n{'='*55}\n")

    DIST.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)

    version_file = manifest_file = None

    if system == "Windows":
        version_file  = BUILD / "version_info.txt"
        manifest_file = BUILD / "app.manifest"
        write_version_file(version_file)
        write_manifest(manifest_file)
        print("  wrote VERSIONINFO resource")
        print("  wrote DPI-aware application manifest")
        if use_upx and not shutil.which("upx"):
            print("  UPX not found — skipping (install with: winget install upx)")
            use_upx = False

    spec_path = write_spec(system, version_file, manifest_file, use_upx)
    print(f"  generated {spec_path.name}\n")

    run([sys.executable, "-m", "PyInstaller",
         str(spec_path), "--distpath", str(DIST),
         "--workpath", str(BUILD), "--noconfirm", "--clean"])

    suffix     = ".exe" if system == "Windows" else ""
    name       = APP_NAME if system == "Windows" else f"{APP_NAME}-{system.lower()}"
    output_exe = DIST / (name + suffix)

    if output_exe.exists():
        size_mb = output_exe.stat().st_size / 1_048_576
        print(f"\n{'='*55}\n  {output_exe.name}  ({size_mb:.1f} MB)\n{'='*55}\n")
    else:
        print(f"\n  ERROR: expected output not found: {output_exe}")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=f"Build {APP_NAME} native executable")
    parser.add_argument("--clean",  action="store_true")
    parser.add_argument("--no-upx", action="store_true")
    args = parser.parse_args()
    if args.clean:
        clean()
    build(use_upx=not args.no_upx)
