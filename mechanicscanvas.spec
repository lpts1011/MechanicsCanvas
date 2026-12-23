# PyInstaller recipe: a macOS .app on macOS, a MechanicsCanvas folder with MechanicsCanvas.exe on Windows.
#
#     pyinstaller --noconfirm mechanicscanvas.spec
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH)  # noqa: F821 - defined by PyInstaller
VERSION = re.search(
    r'__version__ = "([^"]+)"', (ROOT / "src/mechanicscanvas/__init__.py").read_text()
).group(1)
ICON = str(
    ROOT / "assets/icon" / ("MechanicsCanvas.icns" if sys.platform == "darwin" else "MechanicsCanvas.ico")
)

# The window icon lives inside the package and is read with importlib.resources.
datas = [
    ("src/mechanicscanvas/resources/*.png", "mechanicscanvas/resources"),
]
hiddenimports = ["mechanicscanvas.resources"]

a = Analysis(  # noqa: F821
    ["run_mechanicscanvas.py"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MechanicsCanvas",
    icon=ICON,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX is off: compressed Qt libraries are slow to start and can be flagged by antivirus.
    upx=False,
    console=False,
)
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="MechanicsCanvas",
)
# BUNDLE does nothing outside macOS.
app = BUNDLE(  # noqa: F821
    coll,
    name="MechanicsCanvas.app",
    icon=ICON,
    bundle_identifier="com.peichili.mechanicscanvas",
    version=VERSION,
    info_plist={
        "NSHighResolutionCapable": True,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "NSHumanReadableCopyright": "MIT License",
        # Double-clicking a saved .mechanicscanvas file in Finder opens it in the app.
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "MechanicsCanvas problem",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Owner",
                "LSItemContentTypes": ["com.peichili.mechanicscanvas.problem"],
            }
        ],
        "UTExportedTypeDeclarations": [
            {
                "UTTypeIdentifier": "com.peichili.mechanicscanvas.problem",
                "UTTypeDescription": "MechanicsCanvas problem",
                "UTTypeConformsTo": ["public.json"],
                "UTTypeTagSpecification": {"public.filename-extension": ["mechanicscanvas"]},
            }
        ],
    },
)
