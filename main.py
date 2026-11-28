import sys
import os
import json
import ctypes
import winreg
import psutil
import keyboard
from PyQt6.QtCore import Qt, QTimer, QUrl, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QStackedWidget, QComboBox
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from vision_engine import ValorantVision1080p

APP_VERSION = "v1.0.0"

def resource_path(rel_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)

def register_windows_startup():
    """Automatically registers this .exe in Windows Run registry on first launch."""
    if getattr(sys, "frozen", False):
        exe_path = f'"{sys.executable}"'
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0, winreg.KEY_SET_VALUE
            )
            winreg.SetValueEx(key, "V-TACTIX", 0, winreg.REG_SZ, exe_path)
            winreg.CloseKey(key)
        except Exception:
            pass


class TacticalRadarDiagram(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(290, 155)
        self.angles = []
        self.map_name = "HAVEN"

    def update_angles(self, map_name: str, angles: list):
        self.map_name = map_name
        self.angles = angles
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        p.setBrush(QBrush(QColor(15, 20, 28, 210)))
        p.setPen(QPen(QColor(255, 70, 85, 160), 1.5))
        p.drawRoundedRect(2, 2, self.width() - 4, self.height() - 4, 8, 8)

        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for gx in range(30, self.width(), 35):
            p.drawLine(gx, 5, gx, self.height() - 5)
        for gy in range(25, self.height(), 30):
            p.drawLine(5, gy, self.width() - 5, gy)

        p.setPen(QPen(QColor(120, 140, 165, 120), 1.5))
        p.setBrush(QBrush(QColor(40, 52, 68, 130)))
        p.drawRect(25, 25, 65, 55)
        p.drawRect(195, 25, 65, 55)
        p.drawRect(115, 55, 55, 50)

        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.setPen(QColor(180, 195, 210))
        p.drawText(52, 56, "B")
        p.drawText(137, 84, "MID")
        p.drawText(223, 56, "A")

        color_map = {
            "crossfire": QColor(0, 230, 180),
            "one-and-done": QColor(255, 70, 85),
            "elevation": QColor(255, 195, 0),
            "info": QColor(90, 175, 255),
            "hold": QColor(190, 120, 255)
        }

        for idx, ang in enumerate(self.angles, 1):
            px = int((ang["x"] / 100.0) * (self.width() - 30)) + 15
            py = int((ang["y"] / 100.0) * (self.height() - 30)) + 15
            c = color_map.get(ang["type"], QColor(255, 70, 85))

            cone_color = QColor(c.red(), c.green(), c.blue(), 65)
            p.setBrush(QBrush(cone_color))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPie(px - 22, py - 22, 44, 44, 45 * 16, 90 * 16)

            p.setBrush(QBrush(c))
            p.setPen(QPen(QColor(255, 255, 255), 1.2))
            p.drawEllipse(QPointF(px, py), 6, 6)

            p.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            p.drawText(px + 8, py + 4, f"#{idx}")


class VTactixOverlay(QWidget):
    def __init__(self):
        super().__init__()
        with open(resource_path("tactical_db.json"), "r", encoding="utf-8") as f:
            self.db = json.load(f)

        self.vision = ValorantVision1080p()
        self.click_through = True
        self.minimized_hud = False
        self.current_map = "HAVEN"
        self.current_agent = "Sova"

        self._init_window_flags()
        self._build_ui()
        self._register_hotkeys()
        self._start_timers()
        self.refresh_tactical_view()

    def _init_window_flags(self):
        self.setWindowTitle(f"V-TACTIX {APP_VERSION}")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setGeometry(18, 175, 315, 470)

    def set_click_through(self, enabled: bool):
        self.click_through = enabled
        hwnd = int(self.winId())
        ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        if enabled:
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x80000 | 0x20)
            self.mode_badge.setText("🔒 LOCK [F1]")
            self.mode_badge.setStyleSheet("color: #7f8c9b; font-weight: bold; font-size: 10px;")
        else:
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, (ex_style | 0x80000) & ~0x20)
            self.mode_badge.setText("🖱️ EDIT [F1]")
            self.mode_badge.setStyleSheet("color: #00e6b4; font-weight: bold; font-size: 10px;")

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.container = QFrame()
        self.container.setStyleSheet("""
            QFrame#MainCard {
                background-color: rgba(12, 16, 23, 195);
                border: 1px solid rgba(255, 70, 85, 140);
                border-radius: 10px;
            }
            QLabel { color: #eef2f7; font-family: 'Segoe UI'; }
            QPushButton {
                background-color: rgba(255, 255, 255, 18);
                color: #dce3ec;
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 5px;
                padding: 3px 7px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: rgba(255, 70, 85, 160); }
            QComboBox {
                background-color: rgba(25, 32, 44, 220);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 40);
                border-radius: 4px;
                padding: 2px 5px;
                font-size: 11px;
                font-weight: bold;
            }
        """)
        self.container.setObjectName("MainCard")
        card_layout = QVBoxLayout(self.container)
        card_layout.setContentsMargins(10, 8, 10, 8)
        card_layout.setSpacing(6)

        top_bar = QHBoxLayout()
        title_lbl = QLabel(f"◈ V-TACTIX <span style='color:#ff4655'>{APP_VERSION}</span>")
        title_lbl.setStyleSheet("font-size: 11px; font-weight: 800; letter-spacing: 1px;")
        self.mode_badge = QLabel("🔒 LOCK [F1]")
        min_btn = QPushButton("— [F2]")
        min_btn.setFixedWidth(52)
        min_btn.clicked.connect(self.toggle_minimize)

        top_bar.addWidget(title_lbl)
        top_bar.addStretch()
        top_bar.addWidget(self.mode_badge)
        top_bar.addWidget(min_btn)
        card_layout.addLayout(top_bar)

        self.body_widget = QWidget()
        body = QVBoxLayout(self.body_widget)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)

        sel_row = QHBoxLayout()
        self.map_combo = QComboBox()
        self.map_combo.addItems(list(self.db["maps"].keys()))
        self.map_combo.currentTextChanged.connect(self.on_manual_map_change)

        self.agent_combo = QComboBox()
        self.agent_combo.addItems([
            "Sova", "Omen", "Brimstone", "Viper", "Cypher", "Killjoy",
            "Fade", "Breach", "Skye", "Jett", "Raze", "Neon", "Waylay", "Vyse"
        ])
        self.agent_combo.currentTextChanged.connect(self.on_manual_agent_change)

        sel_row.addWidget(QLabel("🗺️"))
        sel_row.addWidget(self.map_combo)
        sel_row.addWidget(QLabel("🎭"))
        sel_row.addWidget(self.agent_combo)
        body.addLayout(sel_row)

        self.comp_label = QLabel()
        self.comp_label.setStyleSheet(
            "background: rgba(255,255,255,10); padding: 4px 6px; border-radius: 5px; font-size: 10px; color: #00e6b4;"
        )
        body.addWidget(self.comp_label)

        self.radar_diagram = TacticalRadarDiagram()
        body.addWidget(self.radar_diagram)

        self.angles_legend = QLabel()
        self.angles_legend.setWordWrap(True)
        self.angles_legend.setStyleSheet("font-size: 10px; color: #cbd5e1;")
        body.addWidget(self.angles_legend)

        tab_row = QHBoxLayout()
        btn_vid = QPushButton("🎬 LINEUP CLIPS")
        btn_tips = QPushButton("⚡ PERFORMANCE")
        btn_vid.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        btn_tips.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        tab_row.addWidget(btn_vid)
        tab_row.addWidget(btn_tips)
        body.addLayout(tab_row)

        self.stack = QStackedWidget()

        vid_page = QWidget()
        v_layout = QVBoxLayout(vid_page)
        v_layout.setContentsMargins(0, 0, 0, 0)
        v_layout.setSpacing(4)
        self.clip_selector = QComboBox()
        self.clip_selector.currentIndexChanged.connect(self.load_selected_video)
        self.webview = QWebEngineView()
        self.webview.setFixedHeight(140)
        self.webview.setStyleSheet("background: transparent;")
        v_layout.addWidget(self.clip_selector)
        v_layout.addWidget(self.webview)
        self.stack.addWidget(vid_page)

        tips_page = QWidget()
        t_layout = QVBoxLayout(tips_page)
        t_layout.setContentsMargins(2, 2, 2, 2)
        self.stats_header = QLabel("K/D/A: 0/0/0  •  FB: 0  •  HS: 24%")
        self.stats_header.setStyleSheet("font-weight: bold; color: #ffc300; font-size: 11px;")
        self.tips_box = QLabel("⏳ Hold [TAB] in Buy Phase to sync match stats.")
        self.tips_box.setWordWrap(True)
        self.tips_box.setStyleSheet("font-size: 10px; color: #e2e8f0; line-height: 1.3;")
        t_layout.addWidget(self.stats_header)
        t_layout.addWidget(self.tips_box)
        t_layout.addStretch()
        self.stack.addWidget(tips_page)

        body.addWidget(self.stack)
        card_layout.addWidget(self.body_widget)
        root.addWidget(self.container)

    def on_manual_map_change(self, map_name: str):
        self.current_map = map_name
        self.refresh_tactical_view()

    def on_manual_agent_change(self, agent_name: str):
        self.current_agent = agent_name
        self.refresh_tactical_view()

    def refresh_tactical_view(self):
        m_data = self.db["maps"].get(self.current_map, self.db["maps"]["HAVEN"])

        comp_str = " • ".join(m_data["comp"])
        self.comp_label.setText(f"★ META: {comp_str}")

        angles = m_data["off_angles"]
        self.radar_diagram.update_angles(self.current_map, angles)
        legend_lines = [f"<b>#{i}</b> [{a['site']}] {a['spot']}" for i, a in enumerate(angles, 1)]
        self.angles_legend.setText("  |  ".join(legend_lines))

        lineups = m_data["lineups"].get(self.current_agent, m_data["lineups"]["DEFAULT"])
        self.clip_selector.blockSignals(True)
        self.clip_selector.clear()
        for item in lineups:
            self.clip_selector.addItem(f"[{item['tag']}] {item['title']}", item["yt_id"])
        self.clip_selector.blockSignals(False)
        self.load_selected_video(0)

    def load_selected_video(self, idx: int):
        yt_id = self.clip_selector.itemData(idx)
        if not yt_id:
            return
        html = f"""
        <html><body style="margin:0;padding:0;background:#0c1017;overflow:hidden;">
        <iframe width="100%" height="140"
            src="https://www.youtube.com/embed/{yt_id}?autoplay=0&controls=1&modestbranding=1&rel=0"
            frameborder="0" allow="autoplay; encrypted-media" allowfullscreen>
        </iframe></body></html>
        """
        self.webview.setHtml(html, QUrl("https://www.youtube.com"))

    def toggle_minimize(self):
        self.minimized_hud = not self.minimized_hud
        self.body_widget.setVisible(not self.minimized_hud)
        if self.minimized_hud:
            self.setFixedHeight(36)
        else:
            self.setFixedHeight(470)

    def _register_hotkeys(self):
        keyboard.add_hotkey("F1", lambda: QTimer.singleShot(0, lambda: self.set_click_through(not self.click_through)))
        keyboard.add_hotkey("F2", lambda: QTimer.singleShot(0, self.toggle_minimize))

    def _start_timers(self):
        self.vision_timer = QTimer(self)
        self.vision_timer.timeout.connect(self._run_vision_cycle)
        self.vision_timer.start(2500)

        self.proc_timer = QTimer(self)
        self.proc_timer.timeout.connect(self._check_valorant_running)
        self.proc_timer.start(4000)

    def _check_valorant_running(self):
        running = any(
            p.info["name"] in ("VALORANT-Win64-Shipping.exe", "VALORANT.exe")
            for p in psutil.process_iter(["name"])
        )
        if running and not self.isVisible():
            self.show()
            self.set_click_through(True)
        elif not running and self.isVisible():
            self.hide()

    def _run_vision_cycle(self):
        if not self.isVisible():
            return
        state = self.vision.scan_tick()

        if state["map"] != self.current_map and state["map"] in self.db["maps"]:
            self.current_map = state["map"]
            self.map_combo.setCurrentText(self.current_map)

        if state["agent"] != self.current_agent:
            self.current_agent = state["agent"]
            idx = self.agent_combo.findText(self.current_agent)
            if idx >= 0:
                self.agent_combo.setCurrentIndex(idx)

        k, d, a = state["kda"]
        self.stats_header.setText(f"K/D/A: {k}/{d}/{a}  •  FB: {state['first_bloods']}  •  HS: {state['hs_pct']}%")
        if state["tips"]:
            formatted = "<br>".join([f"<b>{tag}:</b> {msg}" for tag, msg in state["tips"]])
            self.tips_box.setText(formatted)


if __name__ == "__main__":
    register_windows_startup()
    app = QApplication(sys.argv)
    overlay = VTactixOverlay()
    overlay.show()
    overlay.set_click_through(True)
    sys.exit(app.exec())
