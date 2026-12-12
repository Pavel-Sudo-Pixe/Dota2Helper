# farm_logic.py
import time
import math
import sys
import threading
import ctypes

import cv2
import mss
import numpy as np
import win32api
import win32con

from config import MINIMAP_LEFT, MINIMAP_TOP, MINIMAP_WIDTH, MINIMAP_HEIGHT
from hotkey_manager import HotkeyManager

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _dota_in_foreground():
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd: return True
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
        return not buffer.value.lower() or "dota" in buffer.value.lower()
    except Exception:
        return True


class FarmManager:
    def __init__(self):
        self.enabled = False
        self.hero = "Meepo"
        self.level = 1
        self.manta_key = "C"
        self.use_manta = True
        self.sct = mss.mss()
        self._lock = threading.Lock()
        self._sending = False
        self.hotkey = HotkeyManager(self.trigger)
        self.hotkey.set_hotkey("")

    def set_hero(self, hero):
        if hero in ("Meepo", "Terrorblade", "Naga Siren"):
            self.hero = hero

    def set_level(self, level):
        try:
            self.level = max(1, min(30, int(level)))
        except (TypeError, ValueError):
            self.level = 1

    def set_manta_mode(self, use, key):
        self.use_manta = bool(use)
        key = str(key or "").strip()
        if len(key) == 1 and key.isascii() and key.isalpha():
            self.manta_key = key.upper()
        else:
            self.manta_key = "C"

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)

    def _grab_minimap(self):
        grab = self.sct.grab({
            "left": MINIMAP_LEFT, "top": MINIMAP_TOP,
            "width": MINIMAP_WIDTH, "height": MINIMAP_HEIGHT
        })
        return np.asarray(grab)[:, :, :3].copy()

    def _get_my_pos(self, img_bgr):
        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        mask_green = cv2.inRange(hsv, np.array([35, 150, 150]), np.array([85, 255, 255]))
        cnts_green, _ = cv2.findContours(mask_green, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        green_circles = []
        for cnt in cnts_green:
            area = cv2.contourArea(cnt)
            if 10 < area < 400: 
                M = cv2.moments(cnt)
                if M["m00"] != 0:
                    cx = int(M["m10"] / M["m00"])
                    cy = int(M["m01"] / M["m00"])
                    # Игнор углов
                    if (cx < 40 and cy < 40) or (cx > MINIMAP_WIDTH - 40 and cy < 40) or \
                       (cx < 40 and cy > MINIMAP_HEIGHT - 40) or (cx > MINIMAP_WIDTH - 40 and cy > MINIMAP_HEIGHT - 40):
                        continue
                    green_circles.append((cx, cy, area))

        green_circles.sort(key=lambda x: x[2], reverse=True)
        mask_white = cv2.inRange(hsv, np.array([0, 0, 200]), np.array([180, 50, 255]))

        for cx, cy, area in green_circles:
            y1, y2 = max(0, cy - 20), min(hsv.shape[0], cy + 20)
            x1, x2 = max(0, cx - 20), min(hsv.shape[1], cx + 20)
            if y2 > y1 and x2 > x1:
                roi_white = mask_white[y1:y2, x1:x2]
                if cv2.countNonZero(roi_white) > 10:
                    print(f"[VISION] Герой найден (по стрелке, размер: {int(area)})")
                    return (cx, cy)

        if green_circles:
            cx, cy, area = green_circles[0]
            print(f"[VISION] Герой найден (по размеру: {int(area)})")
            return (cx, cy)

        return None

    def _find_camps(self, img_bgr):
        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        mask_yellow = cv2.inRange(hsv, np.array([10, 70, 50]), np.array([45, 255, 255]))
        cnts, _ = cv2.findContours(mask_yellow, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        camps = []
        for cnt in cnts:
            area = cv2.contourArea(cnt)
            if 8 < area < 300:
                approx = cv2.approxPolyDP(cnt, 0.04 * cv2.arcLength(cnt, True), True)
                if 3 <= len(approx) <= 5:
                    M = cv2.moments(cnt)
                    if M["m00"] != 0:
                        cx = int(M["m10"] / M["m00"])
                        cy = int(M["m01"] / M["m00"])
                        camp_type = "EASY"
                        if area > 50: camp_type = "MEDIUM"
                        if area > 100: camp_type = "HARD"
                        camps.append({"pos": (cx, cy), "type": camp_type})
        return camps

    def _find_enemies(self, img_bgr):
        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        mask_red = cv2.inRange(hsv, np.array([0, 150, 100]), np.array([10, 255, 255])) + \
                   cv2.inRange(hsv, np.array([170, 150, 100]), np.array([180, 255, 255]))
        cnts, _ = cv2.findContours(mask_red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        enemies = []
        for cnt in cnts:
            if 5 < cv2.contourArea(cnt) < 70:
                M = cv2.moments(cnt)
                if M["m00"] != 0:
                    cx = int(M["m10"] / M["m00"])
                    cy = int(M["m01"] / M["m00"])
                    if 100 < cx < 200 and 100 < cy < 200: continue
                    enemies.append((cx, cy))
        return enemies

    def _press_key(self, key_char):
        vk = ord(key_char.upper())
        scan = win32api.MapVirtualKey(vk, 0)
        win32api.keybd_event(vk, scan, 0, 0)
        time.sleep(0.05)
        win32api.keybd_event(vk, scan, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.15)

    def _send_attack(self, local_x, local_y):
        shift_scan = win32api.MapVirtualKey(win32con.VK_SHIFT, 0)
        win32api.keybd_event(win32con.VK_SHIFT, shift_scan, 0, 0)
        time.sleep(0.05)
        a_vk = ord('A')
        a_scan = win32api.MapVirtualKey(a_vk, 0)
        win32api.keybd_event(a_vk, a_scan, 0, 0)
        time.sleep(0.05)
        win32api.keybd_event(a_vk, a_scan, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.05)

        screen_x = MINIMAP_LEFT + local_x
        screen_y = MINIMAP_TOP + local_y
        win32api.SetCursorPos((int(screen_x), int(screen_y)))
        time.sleep(0.05)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.05)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(0.1)

        win32api.keybd_event(win32con.VK_SHIFT, shift_scan, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.1)

    def plan_actions(self, my_pos, img_bgr):
        camps = self._find_camps(img_bgr)
        camps = [c for c in camps if 
                 c["type"] == "EASY" or 
                 (c["type"] == "MEDIUM" and self.level >= 6) or 
                 (c["type"] == "HARD" and self.level >= 15)]
        
        def dist(camp):
            return math.hypot(my_pos[0] - camp["pos"][0], my_pos[1] - camp["pos"][1])
        
        close_camps = [c for c in camps if dist(c) < 150]
        close_camps.sort(key=dist)
        
        enemies = self._find_enemies(img_bgr)
        enemy_on_lane = None
        if enemies:
            enemies.sort(key=lambda e: math.hypot(my_pos[0] - e[0], my_pos[1] - e[1]))
            # 🚨 Манта используется ТОЛЬКО если враг ближе 120 пикселей
            if math.hypot(my_pos[0] - enemies[0][0], my_pos[1] - enemies[0][1]) < 120:
                enemy_on_lane = enemies[0]

        actions = []
        
        if self.hero in ["Meepo", "Naga Siren"]:
            for i, camp in enumerate(close_camps[:3]):
                key = ["2", "3", "4"][i]
                actions.append((key, camp["pos"][0], camp["pos"][1], f"кемп {camp['type']}"))

        elif self.hero == "Terrorblade":
            # 🚨 Манта нажимается ТОЛЬКО если есть лейн-крипы
            if self.use_manta and enemy_on_lane:
                actions.append(("MANTA", enemy_on_lane[0], enemy_on_lane[1], "линия (враги)"))
            
            # Призывные идут на кемп (если Манта заняла линию — на первый кемп)
            if close_camps:
                c = close_camps[0]
                actions.append(("3", c["pos"][0], c["pos"][1], "кемп"))

        return actions
        
        if self.hero in ["Meepo", "Naga Siren"]:
            for i, camp in enumerate(close_camps[:3]):
                key = ["2", "3", "4"][i]
                actions.append((key, camp["pos"][0], camp["pos"][1], f"кемп {camp['type']}"))

        elif self.hero == "Terrorblade":
            # 🚨 Манта нажимается ТОЛЬКО если есть лейн-крипы
            if self.use_manta and enemy_on_lane:
                actions.append(("MANTA", enemy_on_lane[0], enemy_on_lane[1], "линия (враги)"))
            
            # Призывные идут на кемп (если Манта заняла линию — на первый кемп)
            if close_camps:
                c = close_camps[0]
                actions.append(("3", c["pos"][0], c["pos"][1], "кемп"))

        return actions

    def trigger(self):
        if not self.enabled: return
        if not self._lock.acquire(blocking=False): return
        try:
            if self._sending: return
            self._sending = True
            print(f"\n>>> ⚡ Бинд нажат! ({self.hero}, Уровень: {self.level}) <<<")
            
            if not _dota_in_foreground():
                print("[WARN] Окно не Дота.")

            img_bgr = self._grab_minimap()
            my_pos = self._get_my_pos(img_bgr)
            
            if not my_pos:
                print("[!] Не вижу героя. Выдели его (Ctrl+1)!")
                return

            actions = self.plan_actions(my_pos, img_bgr)
            if not actions:
                print("[!] Рядом (в радиусе 150) нет кемпов или врагов.")
                return

            orig_pos = win32api.GetCursorPos()
            for key, x, y, target in actions:
                print(f"  -> {key} -> {target} ({x}, {y})")
                
                if key == "MANTA":
                    # Манта используется только на линии (мы это проверили в plan_actions)
                    self._press_key('1')
                    self._press_key(self.manta_key)
                    time.sleep(0.4)
                    self._press_key('2')
                    self._send_attack(x, y)
                else:
                    self._press_key(key)
                    self._send_attack(x, y)
            
            self._press_key('1')
            print("[VISION] Вернул управление на основу (1).")

            try:
                win32api.SetCursorPos(orig_pos)
            except Exception:
                pass

            print(">>> ✅ Отправка завершена.\n")
        finally:
            self._sending = False
            self._lock.release()