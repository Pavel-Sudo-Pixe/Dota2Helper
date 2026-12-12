# hotkey_manager.py
import ctypes
import time
import threading


class HotkeyManager:
    def __init__(self, callback):
        self.callback = callback
        self.hotkey = ""
        self.vk_code = 0
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()
        print("[HOTKEY] Хук запущен.")

    def set_hotkey(self, key_str):
        k = (key_str or "").strip().lower()
        self.hotkey = k

        if not k:
            self.vk_code = 0
            print("[HOTKEY] Бинд очищен.")
            return

        # 🚨 Правильная конвертация символа в VK-код
        if len(k) == 1:
            try:
                user32 = ctypes.windll.user32
                # Указываем типы аргументов для VkKeyScanW
                user32.VkKeyScanW.argtypes = [ctypes.c_wchar]
                user32.VkKeyScanW.restype = ctypes.c_short

                result = user32.VkKeyScanW(k)  # передаем САМ СИМВОЛ, а не ord()
                if result != -1:
                    self.vk_code = result & 0xFF
                    print(f"[HOTKEY] Бинд: '{k}' (VK=0x{self.vk_code:02X})")
                    return
            except Exception as e:
                print(f"[HOTKEY] Ошибка конвертации: {e}")

        # Спецклавиши
        vk_map = {
            'space': 0x20, 'tab': 0x09, 'enter': 0x0D, 'esc': 0x1B,
            'shift': 0x10, 'ctrl': 0x11, 'alt': 0x12,
        }
        if k in vk_map:
            self.vk_code = vk_map[k]
            print(f"[HOTKEY] Бинд: '{k}' (VK=0x{self.vk_code:02X})")
            return

        if k.startswith('f') and k[1:].isdigit():
            n = int(k[1:])
            if 1 <= n <= 12:
                self.vk_code = 0x6F + n
                print(f"[HOTKEY] Бинд: '{k}' (VK=0x{self.vk_code:02X})")
                return

        self.vk_code = 0
        print(f"[HOTKEY] Неизвестная клавиша: '{k}'")

    def _loop(self):
        user32 = ctypes.windll.user32
        prev_pressed = False

        while self._running:
            if self.vk_code != 0:
                pressed = bool(user32.GetAsyncKeyState(self.vk_code) & 0x8000)
                if pressed and not prev_pressed:
                    print(f"🔥 БИНД '{self.hotkey}' СРАБОТАЛ! 🔥")
                    try:
                        self.callback()
                    except Exception as e:
                        print(f"Ошибка в callback: {e}")
                prev_pressed = pressed
            time.sleep(0.02)

    def stop(self):
        self._running = False