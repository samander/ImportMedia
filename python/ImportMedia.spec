# -*- mode: python ; coding: utf-8 -*-
block_cipher = None
a = Analysis(
    [r'D:\ImportMedia\src\importmedia\__main__.py'],
    pathex=[r'D:\ImportMedia\src'],
    binaries=[],
    datas=[],
    hiddenimports=[
        'PIL._tkinter_finder',
        'PIL.Image', 'PIL.ImageTk',
        'platformdirs',
        'winreg',          # Windows dark mode detection
    ],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=[
        'matplotlib','numpy','scipy','pandas','IPython','pytest',
        'customtkinter',   # fully removed from runtime
    ],
    cipher=block_cipher, noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
    name='ImportMedia',
    debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, upx_exclude=[],
    runtime_tmpdir=None, console=False,
    disable_windowed_traceback=False, argv_emulation=False,
    target_arch=None, codesign_identity=None, entitlements_file=None,
    icon=None, version=r'D:\ImportMedia\build\version_info.txt', manifest=r'D:\ImportMedia\build\app.manifest',
)
