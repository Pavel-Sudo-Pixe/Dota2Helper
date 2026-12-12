# main.py
import sys, os
from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtCore import (Qt, QUrl, QObject, pyqtSlot, pyqtSignal, QFile, QIODevice,
                          QPropertyAnimation, QEasingCurve, QSize)
from PyQt6.QtGui import QColor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineScript
from PyQt6.QtWebChannel import QWebChannel
from pynput import keyboard
from farm_logic import FarmManager


def resource_path(relative):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


UI_FILE = resource_path(os.path.join("gui", "index.html"))

BRIDGE_JS = r"""
(function () {
  function addResizeHandles(api) {
    const S = 8, C = 14;
    const defs = [
      ['l',  'ew-resize',   `left:0;top:${C}px;bottom:${C}px;width:${S}px;`],
      ['r',  'ew-resize',   `right:0;top:${C}px;bottom:${C}px;width:${S}px;`],
      ['t',  'ns-resize',   `top:0;left:${C}px;right:${C}px;height:${S}px;`],
      ['b',  'ns-resize',   `bottom:0;left:${C}px;right:${C}px;height:${S}px;`],
      ['tl', 'nwse-resize', `left:0;top:0;width:${C}px;height:${C}px;`],
      ['br', 'nwse-resize', `right:0;bottom:0;width:${C}px;height:${C}px;`],
      ['tr', 'nesw-resize', `right:0;top:0;width:${C}px;height:${C}px;`],
      ['bl', 'nesw-resize', `left:0;bottom:0;width:${C}px;height:${C}px;`]
    ];
    defs.forEach(([edge, cursor, css]) => {
      const d = document.createElement('div');
      d.style.cssText = 'position:fixed;z-index:99999;cursor:' + cursor + ';' + css;
      d.addEventListener('mousedown', (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        api.start_resize(edge);
      });
      document.body.appendChild(d);
    });
  }

  new QWebChannel(qt.webChannelTransport, function (channel) {
    const b = channel.objects.backend;
    const api = {
      update_settings: (...a) => b.update_settings(...a),
      close_app:     () => b.close_app(),
      minimize_app:  () => b.minimize_app(),
      hide_app:      () => b.hide_app(),
      start_move:    () => b.start_move(),
      start_resize:  (edge) => b.start_resize(edge),
      resize_window: (w, h) => b.resize_window(w, h)
    };
    window.pywebview = { api: api };

    const bar = document.getElementById('drag-region');
    if (bar) {
      bar.addEventListener('mousedown', (e) => {
        if (e.button !== 0 || e.target.closest('button')) return;
        api.start_move();
      });
    }
    addResizeHandles(api);
    console.log('bridge ready');
  });
})();
"""


class DebugPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line, source):
        print(f"[JS] {message} (строка {line})")


class Backend(QObject):
    toggle_visibility = pyqtSignal()

    EDGES = {
        "l": Qt.Edge.LeftEdge,
        "r": Qt.Edge.RightEdge,
        "t": Qt.Edge.TopEdge,
        "b": Qt.Edge.BottomEdge,
        "tl": Qt.Edge.TopEdge | Qt.Edge.LeftEdge,
        "tr": Qt.Edge.TopEdge | Qt.Edge.RightEdge,
        "bl": Qt.Edge.BottomEdge | Qt.Edge.LeftEdge,
        "br": Qt.Edge.BottomEdge | Qt.Edge.RightEdge,
    }

    def __init__(self, window, farm_manager):
        super().__init__()
        self.window = window
        self.farm = farm_manager

    @pyqtSlot(str, str, str, bool, bool, str)
    def update_settings(self, hero, bind, level, farm_enabled, manta_enabled, manta_key):
        try:
            level = int(level)
        except ValueError:
            level = 1

        self.farm.set_hero(hero)
        self.farm.set_level(level)
        self.farm.set_enabled(farm_enabled)
        self.farm.set_manta_mode(manta_enabled, manta_key or "C")

        if bind.strip():
            self.farm.hotkey.set_hotkey(bind)
        else:
            print("[GUI] Бинд не задан!")

        print("[GUI] Настройки применены:", hero, bind, level,
              farm_enabled, manta_enabled, manta_key)

    @pyqtSlot()
    def close_app(self):
        QApplication.quit()

    @pyqtSlot()
    def minimize_app(self):
        self.window.showMinimized()

    @pyqtSlot()
    def hide_app(self):
        self.window.hide()

    @pyqtSlot()
    def start_move(self):
        handle = self.window.windowHandle()
        if handle:
            handle.startSystemMove()

    @pyqtSlot(str)
    def start_resize(self, edge):
        handle = self.window.windowHandle()
        if handle and edge in self.EDGES:
            handle.startSystemResize(self.EDGES[edge])

    @pyqtSlot(int, int)
    def resize_window(self, w, h):
        self.window.animate_size(w, h)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dota 2 Helper")
        self.setMinimumSize(280, 160)
        self.resize(320, 320)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._anim = None

        self.farm_manager = FarmManager()
        self.farm_manager.hotkey.set_hotkey("")

        self.view = QWebEngineView(self)
        self.view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.view.setStyleSheet("background: transparent;")
        self.page = DebugPage(self.view)
        self.page.setBackgroundColor(QColor(0, 0, 0, 0))
        self.view.setPage(self.page)
        self.setCentralWidget(self.view)

        self.backend = Backend(self, self.farm_manager)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("backend", self.backend)
        self.page.setWebChannel(self.channel)

        self._inject_bridge()
        self.view.load(QUrl.fromLocalFile(UI_FILE))

        self.backend.toggle_visibility.connect(self._toggle_visibility)
        self.start_insert_listener()

    def animate_size(self, w, h):
        """Плавно меняет размер окна под содержимое меню."""
        screen = self.screen().availableGeometry()
        w = max(self.minimumWidth(), min(int(w), screen.width() - 20))
        h = max(self.minimumHeight(), min(int(h), screen.height() - 20))

        if self._anim is not None:
            self._anim.stop()

        self._anim = QPropertyAnimation(self, b"size")
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(self.size())
        self._anim.setEndValue(QSize(w, h))
        self._anim.start()

    def _inject_bridge(self):
        f = QFile(":/qtwebchannel/qwebchannel.js")
        if not f.open(QIODevice.OpenModeFlag.ReadOnly):
            print("[ERR] Не найден qwebchannel.js в ресурсах Qt")
            return
        qwc = bytes(f.readAll()).decode("utf-8")
        f.close()

        script = QWebEngineScript()
        script.setName("bridge")
        script.setSourceCode(qwc + "\n" + BRIDGE_JS)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        self.page.scripts().insert(script)

    def _toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()

    def start_insert_listener(self):
        def on_press(key):
            if key == keyboard.Key.insert:
                self.backend.toggle_visibility.emit()

        listener = keyboard.Listener(on_press=on_press)
        listener.daemon = True
        listener.start()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())