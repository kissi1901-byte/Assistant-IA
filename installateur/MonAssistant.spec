# Construction de « Mon Assistant.exe » (dossier complet, sans Python à installer).
# Lancer depuis la racine du projet : .venv\Scripts\python.exe -m PyInstaller installateur\MonAssistant.spec
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = SPECPATH + "\\.."

datas = [
    (ROOT + "\\app\\ui", "app\\ui"),
    (ROOT + "\\app\\langues", "app\\langues"),
]
datas += collect_data_files("faster_whisper")      # détection de la voix (silero_vad.onnx)
datas += collect_data_files("uiautomation")        # DLL de lecture d'écran
datas += collect_data_files("webview")
binaries = collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("onnxruntime")
hidden = (collect_submodules("app") + collect_submodules("webview")
          + ["clr", "comtypes.stream", "sounddevice", "psutil", "uiautomation"])

a = Analysis(
    [ROOT + "\\MonAssistant.py"],
    pathex=[ROOT],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    excludes=["torch", "matplotlib", "IPython", "jupyter", "pytest", "PIL", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Mon Assistant",
    icon=SPECPATH + "\\icone.ico",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Mon Assistant", upx=False)
