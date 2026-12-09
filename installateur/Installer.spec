# Construction de « Installer Mon Assistant.exe » (un seul fichier).
ROOT = SPECPATH + "\\.."

a = Analysis(
    [SPECPATH + "\\installer.py"],
    pathex=[ROOT],
    datas=[(SPECPATH + "\\icone.ico", ".")],
    hiddenimports=["app.setup_ai", "app.tier", "app.version"],
    excludes=["numpy", "faster_whisper", "ctranslate2", "onnxruntime", "webview", "uiautomation",
              "comtypes", "av", "tokenizers", "huggingface_hub", "PIL", "PyInstaller"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="Installer Mon Assistant",
    icon=SPECPATH + "\\icone.ico",
    console=False,
    upx=False,
)
