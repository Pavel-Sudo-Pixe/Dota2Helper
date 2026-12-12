# updater.py
import sys, os, json, tempfile, subprocess, urllib.request

VERSION = "1.0.1"                        # поднимай при каждом релизе
REPO = "Pavel-Sudo-Pixe/Dota2Helper"       # например: ivan123/Farm_helper
ASSET_NAME = "Dota2Helper.exe"           # имя файла, который ты прикладываешь к релизу


def _parse(v):
    return tuple(int(x) for x in v.lstrip("vV").split(".") if x.isdigit())


def check_update():
    """Возвращает (новая_версия, ссылка) или None."""
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/releases/latest",
            headers={"User-Agent": "Dota2Helper"},
        )
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.load(r)
        tag = data["tag_name"]
        if _parse(tag) <= _parse(VERSION):
            return None
        for asset in data.get("assets", []):
            if asset["name"] == ASSET_NAME:
                return tag, asset["browser_download_url"]
    except Exception as e:
        print("[UPDATE] Проверка не удалась:", e)
    return None


def apply_update(url):
    """Скачивает новый exe и подменяет текущий. После True программу нужно закрыть."""
    if not getattr(sys, "frozen", False):
        print("[UPDATE] Обновление работает только из собранного exe")
        return False
    try:
        exe = sys.executable
        new_exe = exe + ".new"
        urllib.request.urlretrieve(url, new_exe)

        bat = os.path.join(tempfile.gettempdir(), "d2h_update.bat")
        with open(bat, "w", encoding="cp866") as f:
            f.write(
                "@echo off\r\n"
                "timeout /t 2 /nobreak >nul\r\n"
                ":retry\r\n"
                f'move /y "{new_exe}" "{exe}" >nul 2>&1 || (timeout /t 1 /nobreak >nul & goto retry)\r\n'
                f'start "" "{exe}"\r\n'
                'del "%~f0"\r\n'
            )

        # чистим переменные PyInstaller, иначе новый exe может решить, что он "дочерний"
        env = os.environ.copy()
        for k in list(env):
            if k.startswith("_PYI") or k == "_MEIPASS2":
                del env[k]
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

        subprocess.Popen(["cmd", "/c", bat], env=env, creationflags=0x08000000)
        return True
    except Exception as e:
        print("[UPDATE] Ошибка обновления:", e)
        return False