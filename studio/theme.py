"""Styles graphiques de DSP4x4 Studio.

Un style ne change pas que les couleurs : il définit aussi les polices, la matière des panneaux, la forme des
boutons rotatifs, des faders et des vumètres, la navigation, la taille des commandes et un bandeau spécifique
sur la Console (VU à aiguille, afficheur VFD, grand volume tactile).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, replace

from PySide6.QtGui import QColor, QFontDatabase


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    panel: str
    panel2: str
    border: str
    text: str
    muted: str
    accent: str
    accent_text: str
    ok: str = "#3DDC84"
    warn: str = "#FFB547"
    danger: str = "#FF5D5D"
    dark: bool = True
    # --- habillage -------------------------------------------------------------
    family: str = "Moderne"        # groupe affiché dans les réglages
    font: str = "Inter"
    mono: str = "JetBrains Mono"
    title_font: str = "Inter"
    radius: int = 12
    knob: str = "arc"              # arc | cap | silver | ring
    fader: str = "classic"         # classic | longthrow | touch
    meter: str = "bar"             # bar | led | vfd
    material: str = "flat"         # flat | glass | console | brushed | soft
    background: str = "solid"      # solid | glow | wood
    nav: str = "side"              # side | dock
    scale: float = 1.0
    banner: str = "none"           # none | vu | vfd | touch
    vfd: str = "#7DF9E4"
    upper: bool = False            # titres en capitales
    strip_bg: str = ""             # fond de tranche (console)
    strip_text: str = ""

    def c(self, attr: str, alpha: int | None = None) -> QColor:
        v = getattr(self, attr)
        if v.startswith("rgba("):
            r, g, b, a = (int(x) for x in v[5:-1].split(","))
            col = QColor(r, g, b, a)
        else:
            col = QColor(v)
        if alpha is not None:
            col.setAlpha(alpha)
        return col

    def px(self, v: float) -> int:
        return int(round(v * self.scale))


_NOCT = Theme("Nocturne", "#0B0E13", "#10151C", "#151B24", "#1E2530", "#E6EDF3", "#8B98A9", "#3DD6F5", "#071318")

THEMES = {
    # ---- Moderne : même habillage, couleurs différentes
    "Nocturne": _NOCT,
    "Braise": replace(_NOCT, name="Braise", bg="#100D0B", panel="#17130F", panel2="#1E1914", border="#2C251E", text="#F2E9DE",
                      muted="#A3968A", accent="#FFB547", accent_text="#1A1205"),
    "Aurore": replace(_NOCT, name="Aurore", bg="#0D0B14", panel="#14111D", panel2="#1A1626", border="#272138", text="#ECE8F7",
                      muted="#968FAD", accent="#A78BFA", accent_text="#120B26"),
    "Forêt": replace(_NOCT, name="Forêt", bg="#0A100D", panel="#0F1713", panel2="#141E19", border="#1E2B24", text="#E3F0E8",
                     muted="#8AA396", accent="#3DDC84", accent_text="#06140C"),
    "Studio clair": replace(_NOCT, name="Studio clair", bg="#F3F4F7", panel="#FFFFFF", panel2="#F6F7F9", border="#E3E6EB",
                            text="#111827", muted="#5B6472", accent="#4F46E5", accent_text="#FFFFFF", ok="#16A34A",
                            warn="#D97706", danger="#DC2626", dark=False),
    # ---- D · Grande console
    "Grande console": Theme("Grande console", "#2B2D31", "#232528", "#1C1D20", "#3A3C41", "#EDE8DC", "#A9A497", "#F2A541",
                            "#1A1206", ok="#3DDC5A", warn="#FFC23D", danger="#E5483B", family="Grande console",
                            font="Barlow Condensed", mono="Share Tech Mono", title_font="Barlow Condensed", radius=4,
                            knob="cap", fader="longthrow", meter="led", material="console", banner="vu", upper=True,
                            strip_bg="qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #C9C5BB, stop:0.4 #DAD6CC, stop:1 #CFCBC1)",
                            strip_text="#2A2723"),
    # ---- E · Verre dépoli
    "Verre dépoli": Theme("Verre dépoli", "#0B0820", "rgba(255,255,255,20)", "rgba(255,255,255,28)", "rgba(255,255,255,55)",
                          "#FFFFFF", "#C9C3E6", "#22D3EE", "#0B0820", ok="#34D399", warn="#FBBF24", danger="#FB7185",
                          family="Verre dépoli", font="Outfit", mono="Outfit", title_font="Outfit", radius=22, knob="ring",
                          fader="touch", meter="bar", material="glass", background="glow", nav="dock"),
    # ---- F · Tactile
    "Tactile": Theme("Tactile", "#F4F1EC", "#FFFFFF", "#EFEAE3", "#E7E2DA", "#1F2937", "#5F6672", "#D9381E", "#FFFFFF",
                     ok="#16A34A", warn="#D97706", danger="#DC2626", dark=False, family="Tactile", font="Nunito", mono="Nunito",
                     title_font="Nunito", radius=22, knob="ring", fader="touch", meter="bar", material="soft", nav="dock",
                     scale=1.25, banner="touch"),
    # ---- G · Hi-fi rétro
    "Hi-fi rétro": Theme("Hi-fi rétro", "#141414", "#1B1B1C", "#232325", "#38383A", "#DADAD6", "#9A9A96", "#7DF9E4", "#04201C",
                         ok="#7DF9E4", warn="#FFD166", danger="#FF6B5B", family="Hi-fi rétro", font="Inter", mono="VT323",
                         title_font="Michroma", radius=4, knob="silver", fader="classic", meter="vfd", material="brushed",
                         background="wood", banner="vfd", upper=True),
}

FAMILIES = ["Moderne", "Grande console", "Verre dépoli", "Tactile", "Hi-fi rétro"]

CHANNEL_COLORS = ["#7DD3FC", "#A5B4FC", "#F9A8D4", "#FCD34D", "#3DD6F5", "#3DDC84", "#FFB547", "#F472B6"]
BAND_COLORS = ["#FF6B6B", "#FFB547", "#3DDC84", "#3DD6F5", "#A78BFA", "#F472B6", "#60A5FA"]
CAP_COLORS = {"HPF": "#5B7DB1", "LPF": "#5B7DB1", "GAIN": "#C0392B", "FRÉQUENCE": "#2E8B57", "FREQ": "#2E8B57", "Q": "#D4A017",
              "SEUIL": "#6C5CE7", "RATIO": "#6C5CE7", "KNEE": "#6C5CE7", "ATTAQUE": "#7F8C8D", "RELÂCHEMENT": "#7F8C8D",
              "MAINTIEN": "#7F8C8D", "DÉLAI": "#7F8C8D", "SEUIL GATE": "#5B7DB1"}


def font_dir() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "fonts")


def load_fonts() -> None:
    d = font_dir()
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.lower().endswith((".ttf", ".otf")):
                QFontDatabase.addApplicationFont(os.path.join(d, f))


def _arrows(t: Theme) -> dict[str, str]:
    """Petites flèches (listes déroulantes, compteurs) dessinées à la couleur du thème, en fichiers PNG."""
    import tempfile
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QPainter, QPixmap, QPolygonF
    d = os.path.join(tempfile.gettempdir(), "dsp4x4studio-arrows")
    os.makedirs(d, exist_ok=True)
    col = t.c("muted")
    out = {}
    for name, pts in (("down", [(2, 4), (10, 4), (6, 9)]), ("up", [(2, 9), (10, 9), (6, 4)])):
        f = os.path.join(d, f"{name}_{col.name()[1:]}.png").replace("\\", "/")
        if not os.path.exists(f):
            pm = QPixmap(12, 12); pm.fill(Qt.transparent)
            p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(col)
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts])); p.end()
            pm.save(f)
        out[name] = f
    return out


def qss(t: Theme) -> str:
    ar = _arrows(t)
    s = t.scale
    fs = lambda v: f"{v * s:.0f}px"   # noqa: E731
    r, r2 = t.radius, max(3, t.radius - 4)
    up = "text-transform: uppercase;" if t.upper else ""
    card_bg = t.panel
    extra = ""
    if t.material == "console":
        extra = f"""
QFrame#strip {{ background: {t.strip_bg}; border: 1px solid #A8A399; border-radius: 2px; }}
QFrame#strip QLabel {{ color: {t.strip_text}; }}
QFrame#strip QLabel#title {{ background: #10301F; color: #7CF2A2; font-family: '{t.mono}'; font-size: {fs(16)};
    border-radius: 3px; padding: 4px; }}
QFrame#strip QPushButton {{ background: #E8E4DA; color: #2A2723; border: 1px solid #6E6A61; border-radius: 3px; }}
QFrame#strip QPushButton#mute:checked {{ background: {t.danger}; color: white; }}
QFrame#strip QPushButton#solo:checked {{ background: #F2C94C; color: #2A2723; }}
QFrame#topbar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #1C1D20, stop:1 #26282C); border-bottom: 3px solid #121315; }}
"""
    elif t.material == "glass":
        extra = f"""
QFrame#card {{ background: rgba(255,255,255,22); border: 1px solid rgba(255,255,255,50); }}
QFrame#strip {{ background: rgba(255,255,255,16); border: 1px solid rgba(255,255,255,40); }}
QFrame#topbar, QFrame#sidebar, QFrame#dock {{ background: rgba(255,255,255,18); border: 1px solid rgba(255,255,255,45); border-radius: 26px; }}
QPushButton {{ border-radius: 16px; }}
QPushButton#primary {{ background: #FFFFFF; color: #1E1B4B; }}
"""
    elif t.material == "soft":
        extra = f"""
QFrame#card {{ border: 0; border-radius: {r + 6}px; }}
QFrame#strip {{ background: #FFFFFF; border: 0; border-radius: {r}px; }}
QFrame#dock {{ background: #FFFFFF; border-top: 1px solid {t.border}; }}
QPushButton {{ border: 0; border-radius: 16px; padding: 10px 18px; font-weight: 800; }}
QPushButton#small {{ padding: 6px 12px; }}
QFrame#topbar QPushButton {{ padding: 6px 10px; }}
QPushButton#big {{ font-size: 30px; font-weight: 800; padding: 0; }}
"""
    elif t.material == "brushed":
        extra = f"""
QFrame#topbar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #E4E4E2, stop:0.6 #B9B9B6, stop:1 #CFCFCC); border: 0; }}
QFrame#topbar QLabel, QFrame#topbar QPushButton {{ color: #1A1A1A; }}
QFrame#topbar QLabel#chip {{ background: #0B1D1B; color: {t.vfd}; border: 1px solid #000; font-family: '{t.mono}'; font-size: {fs(20)}; }}
QFrame#topbar QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #3A3A3C, stop:1 #222224); color: #CFCFCC; border: 1px solid #000; border-radius: 3px; }}
QFrame#topbar QPushButton:checked {{ color: #04201C; background: {t.accent}; }}
QFrame#card {{ background: #1B1B1C; border: 1px solid #000; }}
QFrame#strip {{ background: #202022; border: 1px solid #000; }}
QFrame#strip QLabel#title {{ color: {t.vfd}; font-family: '{t.mono}'; font-size: {fs(20)}; }}
QLabel#value {{ color: {t.vfd}; font-family: '{t.mono}'; font-size: {fs(18)}; }}
QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #3A3A3C, stop:1 #222224); border: 1px solid #000; border-radius: 3px; }}
"""
    return f"""
* {{ font-family: '{t.font}', 'Segoe UI', sans-serif; font-size: {fs(13)}; color: {t.text}; }}
QMainWindow {{ background: {t.bg}; }}
QWidget {{ background: transparent; }}
QFrame#card {{ background: {card_bg}; border: 1px solid {t.border}; border-radius: {r}px; }}
QFrame#strip {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: {r2}px; }}
QFrame#strip[selected="true"] {{ border: 2px solid {t.accent}; }}
QFrame#topbar {{ background: {t.panel}; border-bottom: 1px solid {t.border}; }}
QFrame#sidebar {{ background: {t.panel}; border-right: 1px solid {t.border}; }}
QFrame#dock {{ background: {t.panel}; }}
QLabel#title {{ font-family: '{t.title_font}'; font-size: {fs(12 if t.title_font == "Michroma" else 15)}; font-weight: 600; {up} }}
QLabel#h1 {{ font-family: '{t.title_font}'; font-size: {fs(14 if t.title_font == "Michroma" else 18)}; font-weight: 700; {up} }}
QLabel#muted {{ color: {t.muted}; font-size: {fs(12)}; }}
QLabel#value {{ font-family: '{t.mono}', 'Consolas', monospace; font-weight: 600; }}
QLabel#chip {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: {r2}px; padding: 5px 10px; }}
QPushButton {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: {r2}px; padding: {s * 7:.0f}px {s * 14:.0f}px; }}
QPushButton:hover {{ border-color: {t.accent}; }}
QPushButton:disabled {{ color: {t.muted}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_text}; border: 0; font-weight: 600; }}
QPushButton#danger {{ background: {t.danger}; color: white; border: 0; font-weight: 600; }}
QPushButton:checked {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; }}
QPushButton#mute:checked {{ background: {t.danger}; color: white; border-color: {t.danger}; }}
QPushButton#solo:checked {{ background: {t.warn}; color: #1a1200; border-color: {t.warn}; }}
QPushButton#small {{ padding: {s * 3:.0f}px {s * 8:.0f}px; font-size: {fs(11)}; font-weight: 700; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{ background: {t.panel2}; border: 1px solid {t.border};
    border-radius: {r2}px; padding: 5px 8px; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {t.accent}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox::down-arrow {{ image: url({ar["down"]}); width: 12px; height: 12px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ border: 0; background: transparent; width: 18px; }}
QAbstractSpinBox::up-arrow {{ image: url({ar["up"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({ar["down"]}); width: 10px; height: 10px; }}
QDateEdit::drop-down {{ border: 0; width: 22px; }}
QComboBox QAbstractItemView {{ background: {"#FFFFFF" if not t.dark else "#1A1D24"}; border: 1px solid {t.border};
    selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QCheckBox::indicator {{ width: {fs(16)}; height: {fs(16)}; border-radius: 4px; border: 1px solid {t.border}; background: {t.panel2}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}
QTabBar::tab {{ background: transparent; padding: 7px 14px; border-radius: {r2}px; color: {t.muted}; }}
QTabBar::tab:selected {{ background: {t.panel2}; color: {t.accent}; }}
QTabWidget::pane {{ border: 0; }}
QListWidget, QTableWidget, QTreeWidget {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: {r2}px;
    alternate-background-color: {t.panel}; }}
QListWidget::item:selected, QTableWidget::item:selected, QTreeWidget::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
QHeaderView::section {{ background: {t.panel}; border: 0; padding: 6px; color: {t.muted}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {t.border}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {"#1A1D24" if t.dark else "#FFFFFF"}; color: {t.text}; border: 1px solid {t.border}; padding: 5px; }}
QProgressBar {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 6px; text-align: center; height: 14px; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 6px; }}
QMenu, QDialog, QMessageBox, QInputDialog {{ background: {"#1A1D24" if t.dark else "#FFFFFF"}; }}
QMenu::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
{extra}
"""
