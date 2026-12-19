# -*- mode: python ; coding: utf-8 -*-
"""Spécification PyInstaller — ESN-Toolkit-GUI (onefile ou dossier portable onedir).

Usage depuis la racine du dépôt :
    pyinstaller gui/esn_toolkit.spec --noconfirm --distpath dist --workpath build
    ESN_BUILD_MODE=onedir pyinstaller gui/esn_toolkit.spec --noconfirm --distpath dist --workpath build
"""

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

spec_dir = Path(SPECPATH).resolve()
repo_root = spec_dir.parent
BUILD_MODE = os.environ.get("ESN_BUILD_MODE", "onefile").strip().lower()
if BUILD_MODE not in ("onefile", "onedir"):
    BUILD_MODE = "onefile"

datas = []

# Embarquer uniquement le runtime PowerShell (jamais .git, Docs, Tests, Assets, gui).
for ps1 in sorted(repo_root.glob("Invoke-*.ps1")):
    datas.append((str(ps1), "toolkit"))

for folder in ("Core", "Modules", "Projects", "WebDashboard"):
    src = repo_root / folder
    if src.is_dir():
        datas.append((str(src), f"toolkit/{folder}"))

launcher_ps1 = spec_dir / "ps_launcher.ps1"
if launcher_ps1.is_file():
    datas.append((str(launcher_ps1), "toolkit"))

icon_file = spec_dir / "assets" / "icon.ico"
if icon_file.is_file():
    datas.append((str(icon_file), "gui/assets"))

datas += collect_data_files("customtkinter")

hiddenimports = [
    "customtkinter",
    "PIL._tkinter_finder",
    "tkinter",
    "tkinter.messagebox",
    "tkinter.filedialog",
    *collect_submodules("customtkinter"),
]

excludes = [
    "matplotlib",
    "numpy",
    "pandas",
    "scipy",
    "pytest",
    "IPython",
    "jupyter",
    "notebook",
    "sphinx",
]

a = Analysis(
    [str(spec_dir / "app.py")],
    pathex=[str(repo_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe_kwargs = {
    "name": "ESN-Toolkit-GUI",
    "debug": False,
    "bootloader_ignore_signals": False,
    "strip": False,
    "upx": False,
    "console": False,
    "disable_windowed_traceback": False,
    "manifest": str(spec_dir / "app.manifest"),
    "version": str(spec_dir / "version_info.txt"),
}
if icon_file.is_file():
    exe_kwargs["icon"] = str(icon_file)

if BUILD_MODE == "onedir":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        **exe_kwargs,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="ESN-Toolkit-GUI",
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        **exe_kwargs,
    )
