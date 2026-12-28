# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('tesseract-portable', 'tesseract-portable'),
    ],
    hiddenimports=[
        'pytesseract',
        'PIL', 'PIL.Image', 'PIL.ImageOps',
        'pynput', 'pynput.keyboard', 'pynput._util', 'pynput._util.win32',
        'pydirectinput',
        'pyautogui', 'pyscreeze', 'pymsgbox', 'pytweening', 'mouseinfo',
        'cv2', 'mss',
        'tkinter', 'tkinter.ttk',
        'multiprocessing',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='CaptchaBot',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                  # UPX отключён — меньше проблем с DLL и антивирусами
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,              # GUI-приложение без чёрной консоли
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None
)