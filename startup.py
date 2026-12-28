import sys
import winreg
from pathlib import Path

KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME = 'Chattering Canceler'
PYTHON = Path(sys.executable).with_name('pythonw.exe')
SCRIPT = Path(__file__).resolve().with_name('main.py')
COMMAND = f'"{PYTHON}" "{SCRIPT}" --startup'


def enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            return winreg.QueryValueEx(key, NAME)[0] == COMMAND
    except FileNotFoundError:
        return False


def configure(enable):
    if enable:
        if not PYTHON.is_file():
            raise FileNotFoundError(str(PYTHON))
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, COMMAND)
    elif enabled():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
