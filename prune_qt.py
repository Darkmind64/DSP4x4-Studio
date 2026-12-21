"""Après PyInstaller : retire les DLL / plugins Qt que l'appli n'utilise pas (exe plus léger)."""
import shutil
from pathlib import Path

ROOT = Path(__file__).parent / "dist" / "DSP4x4 Studio" / "_internal" / "PySide6"
DLL_DROP = ("Qt6WebEngine", "Qt6Qml", "Qt6Quick", "Qt63D", "Qt6Multimedia", "Qt6Charts", "Qt6DataVisualization", "Qt6Graphs",
            "Qt6Pdf", "Qt6Sql", "Qt6Test", "Qt6Bluetooth", "Qt6Nfc", "Qt6Positioning", "Qt6Location", "Qt6Sensors",
            "Qt6SerialPort", "Qt6SpatialAudio", "Qt6TextToSpeech", "Qt6RemoteObjects", "Qt6Scxml", "Qt6StateMachine",
            "Qt6Designer", "Qt6Help", "Qt6UiTools", "Qt6WebChannel", "Qt6WebSockets", "Qt6HttpServer", "Qt6ShaderTools",
            "Qt6VirtualKeyboard", "Qt6OpenGLWidgets", "opengl32sw", "avcodec", "avformat", "avutil", "swresample", "swscale")
PLUGIN_DROP = ("qmltooling", "multimedia", "sqldrivers", "position", "sensors", "texttospeech", "virtualkeyboard",
               "networkinformation", "tls", "geoservices", "canbus", "scenegraph", "renderers", "sceneparsers",
               "assetimporters", "designer", "qmllint", "webview")
KEEP_TRANSLATIONS = ("qtbase_fr", "qt_fr")

before = sum(f.stat().st_size for f in ROOT.rglob("*") if f.is_file()) if ROOT.exists() else 0
for f in list(ROOT.glob("*.dll")):
    if f.name.startswith(DLL_DROP):
        f.unlink()
plugins = ROOT / "plugins"
for d in PLUGIN_DROP:
    shutil.rmtree(plugins / d, ignore_errors=True)
for d in ("qml", "resources"):
    shutil.rmtree(ROOT / d, ignore_errors=True)
tr = ROOT / "translations"
if tr.exists():
    for f in tr.glob("*.qm"):
        if not f.stem.startswith(KEEP_TRANSLATIONS):
            f.unlink()
after = sum(f.stat().st_size for f in ROOT.rglob("*") if f.is_file()) if ROOT.exists() else 0
print(f"prune_qt : {before / 1e6:.1f} Mo -> {after / 1e6:.1f} Mo")
