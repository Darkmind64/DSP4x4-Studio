"""Thèmes graphiques de DSP4x4 Studio (famille « Nocturne »)."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor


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

    def c(self, attr: str, alpha: int | None = None) -> QColor:
        col = QColor(getattr(self, attr))
        if alpha is not None:
            col.setAlpha(alpha)
        return col


THEMES = {
    "Nocturne": Theme("Nocturne", "#0B0E13", "#10151C", "#151B24", "#1E2530", "#E6EDF3", "#8B98A9", "#3DD6F5", "#071318"),
    "Braise": Theme("Braise", "#100D0B", "#17130F", "#1E1914", "#2C251E", "#F2E9DE", "#A3968A", "#FFB547", "#1A1205"),
    "Aurore": Theme("Aurore", "#0D0B14", "#14111D", "#1A1626", "#272138", "#ECE8F7", "#968FAD", "#A78BFA", "#120B26"),
    "Forêt": Theme("Forêt", "#0A100D", "#0F1713", "#141E19", "#1E2B24", "#E3F0E8", "#8AA396", "#3DDC84", "#06140C"),
    "Studio clair": Theme("Studio clair", "#F3F4F7", "#FFFFFF", "#F6F7F9", "#E3E6EB", "#111827", "#5B6472", "#4F46E5", "#FFFFFF",
                          ok="#16A34A", warn="#D97706", danger="#DC2626", dark=False),
}

# couleur de repère par canal (InA..InD, Out1..Out4) et par bande PEQ
CHANNEL_COLORS = ["#7DD3FC", "#A5B4FC", "#F9A8D4", "#FCD34D", "#3DD6F5", "#3DDC84", "#FFB547", "#F472B6"]
BAND_COLORS = ["#FF6B6B", "#FFB547", "#3DDC84", "#3DD6F5", "#A78BFA", "#F472B6", "#60A5FA"]


def qss(t: Theme) -> str:
    return f"""
* {{ font-family: 'Inter', 'Segoe UI', sans-serif; font-size: 13px; color: {t.text}; }}
QMainWindow, QWidget#root {{ background: {t.bg}; }}
QWidget {{ background: transparent; }}
QFrame#card {{ background: {t.panel}; border: 1px solid {t.border}; border-radius: 12px; }}
QFrame#strip {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 10px; }}
QFrame#strip[selected="true"] {{ border: 1px solid {t.accent}; }}
QFrame#topbar {{ background: {t.panel}; border-bottom: 1px solid {t.border}; }}
QFrame#sidebar {{ background: {t.panel}; border-right: 1px solid {t.border}; }}
QLabel#title {{ font-size: 15px; font-weight: 600; }}
QLabel#h1 {{ font-size: 18px; font-weight: 700; }}
QLabel#muted {{ color: {t.muted}; font-size: 12px; }}
QLabel#value {{ font-family: 'JetBrains Mono', 'Cascadia Mono', 'Consolas', monospace; font-weight: 600; }}
QLabel#chip {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 8px; padding: 5px 10px; }}
QPushButton {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {t.accent}; }}
QPushButton:disabled {{ color: {t.muted}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_text}; border: 0; font-weight: 600; }}
QPushButton#danger {{ background: {t.danger}; color: white; border: 0; font-weight: 600; }}
QPushButton:checked {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; }}
QPushButton#mute:checked {{ background: {t.danger}; color: white; border-color: {t.danger}; }}
QPushButton#solo:checked {{ background: {t.warn}; color: #1a1200; border-color: {t.warn}; }}
QPushButton#small {{ padding: 3px 8px; font-size: 11px; font-weight: 700; border-radius: 6px; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 8px; padding: 5px 8px; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {t.accent}; }}
QComboBox QAbstractItemView {{ background: {t.panel2}; border: 1px solid {t.border}; selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 16px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {t.border}; background: {t.panel2}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}
QTabBar::tab {{ background: transparent; padding: 7px 14px; border-radius: 8px; color: {t.muted}; }}
QTabBar::tab:selected {{ background: {t.panel2}; color: {t.accent}; }}
QTabWidget::pane {{ border: 0; }}
QListWidget, QTableWidget {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 8px; alternate-background-color: {t.panel}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
QHeaderView::section {{ background: {t.panel}; border: 0; padding: 6px; color: {t.muted}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {t.border}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {t.panel2}; color: {t.text}; border: 1px solid {t.border}; padding: 5px; }}
QProgressBar {{ background: {t.panel2}; border: 1px solid {t.border}; border-radius: 6px; text-align: center; height: 14px; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 6px; }}
QMenu {{ background: {t.panel2}; border: 1px solid {t.border}; }}
QMenu::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
"""
