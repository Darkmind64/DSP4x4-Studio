"""Fenêtre principale de DSP4x4 Studio."""
from __future__ import annotations

import sys

from PySide6.QtCore import QProcess, QRectF, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from dsp4x4 import protocol as P

from . import __version__, crash, history, skins
from .controller import Controller
from .edit import Editor
from .integrations import ClipWatch, KnobReader, Master, MqttBridge, SignalWatch
from .measure import MeasurePage
from .pages_main import ConsolePage, InputsPage, OutputsPage, Page, RoutingPage
from .pages_tools import DiagnosticPage, PresetsPage, ToolsPage, slot_name
from .theme import THEMES, qss
from .updater import Updater, run_installer
from .widgets import NavButton, Themed, card, label

SETTINGS = ("AAMI", "DSP4x4 Studio")      # remplacé par les tests (réglages isolés)


def wrapped(l):
    l.setWordWrap(True)
    return l


def app_icon(accent="#3DD6F5") -> QIcon:
    pm = QPixmap(128, 128); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen); p.setBrush(QColor("#0B0E13")); p.drawRoundedRect(QRectF(4, 4, 120, 120), 28, 28)
    p.setPen(QPen(QColor(accent), 10, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(Qt.NoBrush)
    path = QPainterPath(); path.moveTo(24, 82); path.lineTo(46, 46); path.lineTo(66, 72); path.lineTo(86, 34); path.lineTo(104, 60)
    p.drawPath(path); p.end()
    return QIcon(pm)


class SettingsPage(Page):
    def __init__(self, ed, win):
        super().__init__(ed, win)
        s = win.settings
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(12)
        v.setSpacing(8)
        v.addWidget(label("Réglages", "h1"))
        row = QHBoxLayout(); row.setSpacing(14)
        # thèmes
        tc = card(); tl = QVBoxLayout(tc); tl.setContentsMargins(16, 14, 16, 14)
        tl.addWidget(label("Style", "title"))
        self.themes = QButtonGroup(self)
        last_fam = None
        for name, t in THEMES.items():
            grp = "Moderne · couleurs" if t.family == "Moderne" else "Styles"
            if grp != last_fam:
                last_fam = grp
                tl.addWidget(label(grp, "muted"))
            b = QPushButton(f"  {name}"); b.setCheckable(True)
            pm = QPixmap(36, 18); pm.fill(Qt.transparent); pp = QPainter(pm); pp.setRenderHint(QPainter.Antialiasing)
            pp.setBrush(QColor(t.bg)); pp.setPen(t.c("border")); pp.drawRoundedRect(0, 0, 35, 17, 4, 4)
            pp.setBrush(QColor(t.accent)); pp.setPen(Qt.NoPen); pp.drawEllipse(20, 3, 12, 12); pp.end()
            b.setIcon(QIcon(pm)); b.setIconSize(pm.size()); b.setStyleSheet("text-align:left")
            self.themes.addButton(b); tl.addWidget(b)
            if name == win.theme.name:
                b.setChecked(True)
            b.clicked.connect(lambda _, n=name: win.set_theme(n))
        tl.addStretch()
        row.addWidget(tc, 0, Qt.AlignTop)
        right = QGridLayout(); right.setSpacing(14); row.addLayout(right, 1)
        # bouton USB + volume
        kc = card(); kl = QGridLayout(kc); kl.setContentsMargins(16, 14, 16, 14)
        kl.addWidget(label("Volume général et bouton USB", "title"), 0, 0, 1, 2)
        kl.addWidget(wrapped(label("Le volume général décale ensemble les 4 sorties (l'équilibre entre elles est conservé).", "muted")), 1, 0, 1, 2)
        self.k_on = QCheckBox("Piloter avec le bouton USB"); self.k_on.setToolTip("Encodeur = volume, clic = mute")
        self.k_on.setChecked(s.value("knob/enabled", True, type=bool))
        self.step = QDoubleSpinBox(); self.step.setRange(0.5, 6); self.step.setSingleStep(0.5); self.step.setSuffix(" dB par cran")
        self.step.setValue(win.master.step)
        self.k_status = label("", "muted")
        kl.addWidget(self.k_on, 2, 0, 1, 2); kl.addWidget(label("Pas"), 3, 0); kl.addWidget(self.step, 3, 1)
        kl.addWidget(self.k_status, 4, 0, 1, 2)
        kl.addWidget(wrapped(label("Windows réagit aussi aux touches volume du bouton : si besoin, reprogramme-le sur d'autres touches avec son logiciel.", "muted")), 5, 0, 1, 2)
        kl.setRowStretch(6, 1)
        right.addWidget(kc, 0, 0)
        # MQTT
        mc = card(); ml = QGridLayout(mc); ml.setContentsMargins(16, 14, 16, 14)
        ml.addWidget(label("Home Assistant (MQTT)", "title"), 0, 0, 1, 2)
        self.m_on = QCheckBox("Activer"); self.m_on.setChecked(s.value("mqtt/enabled", False, type=bool))
        self.m_host = QLineEdit(s.value("mqtt/host", "homeassistant.local"))
        self.m_port = QSpinBox(); self.m_port.setRange(1, 65535); self.m_port.setValue(int(s.value("mqtt/port", 1883)))
        self.m_user = QLineEdit(s.value("mqtt/user", ""))
        self.m_pass = QLineEdit(s.value("mqtt/password", "")); self.m_pass.setEchoMode(QLineEdit.Password)
        for i, (t, w) in enumerate((("Serveur", self.m_host), ("Port", self.m_port), ("Utilisateur", self.m_user), ("Mot de passe", self.m_pass)), 2):
            ml.addWidget(label(t), i, 0); ml.addWidget(w, i, 1)
        ml.addWidget(self.m_on, 1, 0, 1, 2)
        b = QPushButton("Connecter"); b.setObjectName("primary"); ml.addWidget(b, 6, 0, 1, 2)
        self.m_status = label("", "muted"); ml.addWidget(self.m_status, 7, 0, 1, 2)
        ml.addWidget(wrapped(label("Entités créées : Volume (dB), Mute, Preset, Saturation, Limiteur actif, Signal présent (coupé après 60 s de silence).", "muted")), 8, 0, 1, 2)
        ml.setRowStretch(9, 1)
        right.addWidget(mc, 0, 1)
        # alertes
        ac = card(); al = QGridLayout(ac); al.setContentsMargins(16, 14, 16, 14)
        al.addWidget(label("Alerte saturation", "title"), 0, 0, 1, 2)
        self.c_on = QCheckBox("Surveiller les niveaux"); self.c_on.setChecked(win.clip.enabled)
        self.c_thr = QDoubleSpinBox(); self.c_thr.setRange(-12, 0); self.c_thr.setSingleStep(0.5); self.c_thr.setSuffix(" dBFS")
        self.c_thr.setValue(win.clip.threshold)
        self.c_win = QCheckBox("Notification Windows"); self.c_win.setChecked(s.value("clip/windows", True, type=bool))
        al.addWidget(self.c_on, 1, 0, 1, 2); al.addWidget(label("Seuil"), 2, 0); al.addWidget(self.c_thr, 2, 1)
        al.addWidget(self.c_win, 3, 0, 1, 2)
        al.addWidget(wrapped(label("Alerte aussi Home Assistant (capteur « Saturation » + évènement) si MQTT est actif.", "muted")), 4, 0, 1, 2)
        al.setRowStretch(5, 1)
        right.addWidget(ac, 1, 0)
        self.c_on.toggled.connect(lambda on: (setattr(win.clip, "enabled", on), s.setValue("clip/enabled", on)))
        self.c_thr.valueChanged.connect(lambda x: (setattr(win.clip, "threshold", x), s.setValue("clip/threshold", x)))
        self.c_win.toggled.connect(lambda on: s.setValue("clip/windows", on))
        v.addLayout(row)
        uc = card(); ul = QGridLayout(uc); ul.setContentsMargins(16, 14, 16, 14)
        ul.addWidget(label("Mises à jour", "title"), 0, 0, 1, 3)
        self.u_auto = QCheckBox("Vérifier au démarrage (une fois par jour)"); self.u_auto.setChecked(win.updater.enabled)
        b_up = QPushButton("Vérifier maintenant")
        self.u_status = label(f"Version installée : {__version__}", "muted")
        ul.addWidget(self.u_auto, 1, 0); ul.addWidget(b_up, 1, 1); ul.addWidget(self.u_status, 2, 0, 1, 3)
        self.b_auto_bak = QCheckBox("Sauvegarde complète automatique du DSP (une fois par semaine)")
        self.b_auto_bak.setChecked(s.value("backup/auto", True, type=bool))
        self.b_auto_bak.toggled.connect(lambda on: s.setValue("backup/auto", on))
        ul.addWidget(self.b_auto_bak, 3, 0, 1, 3)
        self.fw_lbl = label(f"Firmware du DSP : {win.fw_build or '— (lu à la connexion)'}", "muted")
        win.ctl.firmware.connect(lambda b: self.fw_lbl.setText(f"Firmware du DSP : {b}"))
        ul.addWidget(self.fw_lbl, 4, 0, 1, 3)
        self.nas_path = QLineEdit(s.value("backup/nas", ""))
        self.nas_path.setPlaceholderText(r"\\NAS\partage\DSP  ou  Z:\Sauvegardes")
        self.nas_path.setToolTip("Les sauvegardes complètes y sont aussi copiées (redondance).")
        self.nas_path.editingFinished.connect(lambda: s.setValue("backup/nas", self.nas_path.text()))
        b_nas = QPushButton("Parcourir…"); b_nas.clicked.connect(self._pick_nas)
        ul.addWidget(label("Sauvegarde réseau (NAS)"), 5, 0); ul.addWidget(self.nas_path, 5, 1); ul.addWidget(b_nas, 5, 2)
        ul.setColumnStretch(1, 1); ul.setColumnStretch(2, 0)
        self.u_auto.toggled.connect(lambda on: s.setValue("update/auto", on))
        b_up.clicked.connect(lambda: (self.u_status.setText("Vérification…"), win.updater.check(manual=True)))
        win.updater.upToDate.connect(lambda v: self.u_status.setText(f"Version {v} : à jour"))
        win.updater.failed.connect(self.u_status.setText)
        lc = card(); ll = QGridLayout(lc); ll.setContentsMargins(16, 14, 16, 14)
        ll.addWidget(label("Journal et rapports d'erreur", "title"), 0, 0, 1, 2)
        ll.addWidget(label("En cas d'erreur, un rapport est enregistré automatiquement.", "muted"), 1, 0, 1, 2)
        b_log = QPushButton("Ouvrir le dossier des journaux"); ll.addWidget(b_log, 2, 0)
        b_log.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(crash.log_dir()))))
        right.addWidget(uc, 1, 1); right.addWidget(lc, 2, 0, 1, 2)
        right.setColumnStretch(0, 1); right.setColumnStretch(1, 1)
        v.addWidget(label(f"DSP4x4 Studio {__version__} · protocole décodé le 21/12/2026 · Davy Eprinchard A.A.M.I", "muted"))
        v.addStretch()
        self.k_on.toggled.connect(win.set_knob)
        self.step.valueChanged.connect(lambda x: (setattr(win.master, "step", x), s.setValue("master/step", x)))
        b.clicked.connect(self._mqtt)
        win.knob.status.connect(self.k_status.setText)
        win.mqtt.status.connect(self.m_status.setText)

    def _pick_nas(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Dossier de sauvegarde réseau", self.nas_path.text() or "")
        if d:
            self.nas_path.setText(d); self.win.settings.setValue("backup/nas", d)

    def _mqtt(self):
        s = self.win.settings
        for k, w in (("host", self.m_host), ("user", self.m_user), ("password", self.m_pass)):
            s.setValue(f"mqtt/{k}", w.text())
        s.setValue("mqtt/port", self.m_port.value()); s.setValue("mqtt/enabled", self.m_on.isChecked())
        if self.m_on.isChecked():
            self.win.mqtt.start(self.m_host.text(), self.m_port.value(), self.m_user.text(), self.m_pass.text())
        else:
            self.win.mqtt.stop(); self.m_status.setText("MQTT désactivé")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(*SETTINGS)
        self.theme = THEMES.get(self.settings.value("theme", "Nocturne"), THEMES["Nocturne"])
        Themed.theme = self.theme
        QApplication.instance().setStyleSheet(qss(self.theme))
        self.setWindowTitle("DSP4x4 Studio")
        self.fw_build = ""
        self.setWindowIcon(app_icon(self.theme.accent))
        self.resize(1440, 900)
        self.setMinimumSize(1180, 760)
        self.ctl = Controller()
        self.ed = Editor(self.ctl, self.settings)
        self.master = Master(self.ed, self.settings)
        self.knob = KnobReader()
        self.mqtt = MqttBridge()
        self.updater = Updater(self.settings)
        self.signal = SignalWatch(float(self.settings.value("signal/off_delay", 60)))
        self.clip = ClipWatch(float(self.settings.value("clip/threshold", -1.0)))
        self.clip.enabled = self.settings.value("clip/enabled", True, type=bool)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app_icon(self.theme.accent), self); self.tray.setToolTip("DSP4x4 Studio"); self.tray.show()
        self.slot = 0
        self.names = [""] * 31

        root = _Root(); root.setObjectName("root"); self.setCentralWidget(root)
        dock = self.theme.nav == "dock"
        outer = QVBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        outer.addWidget(self._topbar())
        body = QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0)
        if dock:
            side = QFrame(); side.setObjectName("dock")
            sl = QHBoxLayout(side); sl.setContentsMargins(16, 6, 16, 6); sl.setSpacing(6)
            sl.addStretch()
        else:
            side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(84)
            sl = QVBoxLayout(side); sl.setContentsMargins(8, 12, 8, 12); sl.setSpacing(4)
        self.stack = QStackedWidget()
        self.pages: dict[str, Page] = {}
        self.nav = QButtonGroup(self)
        spec = [("console", "Console", "mix", ConsolePage), ("outputs", "Sorties", "out", OutputsPage),
                ("inputs", "Entrées", "in", InputsPage), ("routing", "Routage", "route", RoutingPage),
                ("presets", "Presets", "preset", PresetsPage), ("tools", "Assistants", "tools", ToolsPage),
                ("measure", "Mesure", "measure", MeasurePage),
                ("diag", "Diagnostic", "settings", DiagnosticPage)]
        for key, text, icon, cls in spec:
            self._add_page(key, text, icon, cls(self.ed, self), sl)
        sl.addStretch()
        self._add_page("settings", "Réglages", "settings", SettingsPage(self.ed, self), sl)
        if dock:
            sl.addStretch()
            body.addWidget(self.stack, 1)
            outer.addLayout(body, 1)
            wrap = QHBoxLayout(); m = 10 if self.theme.material == "glass" else 0
            wrap.setContentsMargins(m, 0, m, m); wrap.addWidget(side); outer.addLayout(wrap)
        else:
            body.addWidget(side); body.addWidget(self.stack, 1)
            outer.addLayout(body, 1)
        self.toast_lbl = QLabel(self); self.toast_lbl.hide()
        self.toast_timer = QTimer(self, singleShot=True, interval=3500, timeout=self.toast_lbl.hide)
        self.prog_bar = QProgressBar(self); self.prog_bar.hide(); self.prog_bar.setFixedWidth(320)

        # signaux
        self.ctl.connectionChanged.connect(self._conn)
        self.ctl.programChanged.connect(lambda p: self.refresh_all())
        self.ctl.paramChanged.connect(self._param)
        self.ctl.message.connect(self.toast)
        self.ctl.presetNames.connect(self._names)
        self.ctl.currentSlot.connect(self._slot)
        self.ctl.undoState.connect(lambda u, r: (self.b_undo.setEnabled(u), self.b_redo.setEnabled(r)))
        self.ctl.progress.connect(self._progress)
        self.master.changed.connect(self._master_ui)
        self.master.changed.connect(lambda *_: self._publish_state())
        self.ctl.loaded.connect(self.master.reset)
        self.ctl.loaded.connect(self._maybe_auto_backup)
        self.ctl.firmware.connect(self._firmware)
        self.knob.turned.connect(self.master.nudge)
        self.knob.pressed.connect(self.master.toggle_mute)
        self.mqtt.command.connect(self._mqtt_cmd)
        self.ctl.meters.connect(self.clip.feed)
        self.clip.alert.connect(self._clip)
        self.clip.cleared.connect(lambda: self.mqtt.publish_clip(False))
        self.clip.limitChanged.connect(lambda m: self.mqtt.publish_limit(m, [self.display_name(4 + k) for k in range(4)]))
        self.ctl.loaded.connect(self._names_to_dsp)
        self.ctl.meters.connect(self.signal.feed)
        self.signal.changed.connect(self.mqtt.publish_signal)
        self.signal.changed.connect(self._signal_ui)
        self.ctl.stored.connect(self._archive)
        self.updater.available.connect(self._update_available)
        self.updater.progress.connect(lambda n, t: self._progress(n // 1024, max(t // 1024, 1), "Téléchargement (Ko)"))
        self.updater.downloaded.connect(self._install_update)
        self.updater.failed.connect(lambda m: self.toast("warn", m))
        self._refresh_timer = QTimer(self, singleShot=True, interval=80, timeout=self._refresh_current)
        self._state_timer = QTimer(self, interval=2000, timeout=self._publish_state); self._state_timer.start()
        QShortcut(QKeySequence.Undo, self, self.ctl.undo)
        QShortcut(QKeySequence("Ctrl+Y"), self, self.ctl.redo)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self, self.ctl.redo)
        QShortcut(QKeySequence.Save, self, self._store_dialog)
        for i in range(8):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda i=i: self.nav.buttons()[i].click())
        if self.settings.value("knob/enabled", True, type=bool):
            self.knob.start()
        if self.settings.value("mqtt/enabled", False, type=bool):
            s = self.settings
            self.mqtt.start(s.value("mqtt/host", ""), int(s.value("mqtt/port", 1883)), s.value("mqtt/user", ""), s.value("mqtt/password", ""))
        self.go("console")
        self.refresh_all()
        self.ctl.start()
        QTimer.singleShot(4000, self.updater.check)
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)

    # ------------------------------------------------------------ structure
    def _add_page(self, key, text, icon, page, lay):
        dock = self.theme.nav == "dock"
        b = NavButton(text, icon, dock=dock); self.nav.addButton(b)
        lay.addWidget(b, 0, Qt.AlignVCenter if dock else Qt.AlignHCenter)
        b.clicked.connect(lambda _, k=key: self.go(k))
        self.pages[key] = page
        # chaque page dans une zone défilante : si la fenêtre est plus petite que ce que la page demande,
        # elle défile au lieu d'être écrasée (éléments qui se chevauchent ou disparaissent)
        sc = QScrollArea(); sc.setWidget(page); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        sc.viewport().setAutoFillBackground(False); sc.setStyleSheet("QScrollArea{background:transparent}")
        sc.setObjectName("pagescroll"); page._scroll = sc
        self.stack.addWidget(sc)
        page._nav = b

    def _topbar(self):
        bar = QFrame(); bar.setObjectName("topbar"); bar.setFixedHeight(self.theme.px(58))
        h = QHBoxLayout(bar); h.setContentsMargins(18, 0, 18, 0); h.setSpacing(12)
        logo = QLabel(); logo.setPixmap(app_icon(self.theme.accent).pixmap(26, 26)); self.logo = logo
        h.addWidget(logo)
        t = label("DSP4x4 Studio", "h1"); h.addWidget(t); self.title_lbl = t
        self.topbar = bar
        self.chip_dev = label("● Recherche du DSP…", "chip"); h.addWidget(self.chip_dev)
        self.chip_sig = label("♪ signal", "chip"); self.chip_sig.setToolTip("Le DSP reçoit un signal audio")
        self.chip_sig.setVisible(False); h.addWidget(self.chip_sig)
        for c in (self.chip_dev, self.chip_sig):
            c.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.chip_preset = QPushButton("Preset —"); self.chip_preset.setToolTip("Aller aux presets")
        self.chip_preset.clicked.connect(lambda: self.go("presets")); h.addWidget(self.chip_preset)
        h.addSpacing(10)
        self.vol_lbl = label("Volume", "muted"); h.addWidget(self.vol_lbl)
        self.b_vdn = QPushButton("−"); self.b_vup = QPushButton("+")
        self.vol = label("0.0 dB", "value")
        self.b_vmute = QPushButton("Mute"); self.b_vmute.setCheckable(True); self.b_vmute.setObjectName("mute")
        for b in (self.b_vdn, self.b_vup):
            b.setFixedWidth(self.theme.px(34))
        h.addWidget(self.b_vdn); h.addWidget(self.vol); h.addWidget(self.b_vup); h.addWidget(self.b_vmute)
        self.b_vdn.clicked.connect(lambda: self.master.nudge(-1))
        self.b_vup.clicked.connect(lambda: self.master.nudge(1))
        self.b_vmute.clicked.connect(lambda on: self.master.set_mute(on))
        h.addStretch()
        self.ab = QButtonGroup(self)
        for s in ("A", "B"):
            b = QPushButton(s); b.setCheckable(True); b.setFixedWidth(self.theme.px(40)); b.setToolTip("Comparer deux réglages")
            self.ab.addButton(b); h.addWidget(b)
            b.clicked.connect(lambda _, s=s: self.ctl.ab_switch(s))
            if s == "A":
                b.setChecked(True)
        self.b_undo = QPushButton("Annuler"); self.b_undo.setEnabled(False); self.b_undo.clicked.connect(self.ctl.undo)
        self.b_redo = QPushButton("Rétablir"); self.b_redo.setEnabled(False); self.b_redo.clicked.connect(self.ctl.redo)
        h.addWidget(self.b_undo); h.addWidget(self.b_redo)
        b = QPushButton("Enregistrer dans le DSP"); b.setObjectName("primary"); b.clicked.connect(self._store_dialog)
        b.setToolTip("Enregistrer le réglage dans un emplacement du DSP (Ctrl+S)")
        h.addWidget(b); self.b_store = b
        self._compact = -1
        return bar

    def _fit_topbar(self):
        """Barre du haut adaptative : on raccourcit progressivement les libellés si la fenêtre est étroite."""
        if not hasattr(self, "b_store"):
            return
        avail = self.width()
        for lvl in range(5):
            self._apply_compact(lvl)
            if self.topbar.layout().sizeHint().width() <= avail or lvl == 4:
                break

    def _apply_compact(self, lvl):
        if lvl == self._compact:
            return
        self._compact = lvl
        self.title_lbl.setVisible(lvl < 1)
        self.vol_lbl.setVisible(lvl < 2)
        self.b_store.setText("Enregistrer dans le DSP" if lvl < 2 else "Enregistrer")
        self.b_undo.setText("Annuler" if lvl < 3 else "↶"); self.b_redo.setText("Rétablir" if lvl < 3 else "↷")
        self.b_undo.setToolTip("Annuler (Ctrl+Z)"); self.b_redo.setToolTip("Rétablir (Ctrl+Y)")
        self._slot(self.slot) if hasattr(self, "names") else None
        self._conn_text()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_topbar()
        QTimer.singleShot(0, self._fit_pages)

    def _fit_pages(self):
        """Console : sur un écran bas, on replie la liste des bandes plutôt que de faire défiler la page."""
        con = self.pages.get("console") if hasattr(self, "pages") else None
        if not con:
            return
        vp = con._scroll.viewport().height()
        con.band.set_compact(False)
        need = max(con.minimumSizeHint().height(), con.heightForWidth(con._scroll.viewport().width()))
        if need > vp:
            con.band.set_compact(True)

    # -------------------------------------------------------------- navigation
    def go(self, key, arg=None):
        cur = self.stack.currentWidget().widget()
        if hasattr(cur, "leave"):
            cur.leave()
        page = self.pages[key]
        page._nav.setChecked(True)
        self.stack.setCurrentWidget(page._scroll)
        page.refresh()
        if key == "console":
            self._fit_pages()
        if key == "inputs" and arg is not None:
            page.focus(arg)

    def refresh_all(self):
        self._refresh_current()

    def _refresh_current(self):
        self.stack.currentWidget().widget().refresh()

    def _param(self, what):
        self._refresh_timer.start()

    # ------------------------------------------------------------------ noms
    def display_name(self, ch: int) -> str:
        """Nom affiché : le nom long du PC s'il correspond encore au nom gardé dans le DSP,
        sinon celui du DSP (renommé ailleurs, ou PC qui ne le connaît pas)."""
        from .edit import dsp_name
        prog = self.ctl.prog
        dev = (prog.inputs + prog.outputs)[ch].name if prog else ""
        default = (P.IN_NAMES + P.OUT_NAMES)[ch]
        pc = self.settings.value(f"names/{ch}", "")
        if pc and (not self.ctl.connected or dsp_name(pc) == dsp_name(dev) or dev in ("", default)):
            return pc
        return dev or default

    def set_display_name(self, ch: int, name: str, refresh=True):
        name = name.strip()
        self.settings.setValue(f"names/{ch}", name)
        self.ed.rename(ch, name or (P.IN_NAMES + P.OUT_NAMES)[ch])
        if refresh:
            self.refresh_all()

    # ------------------------------------------------------------------ état
    def _firmware(self, build):
        self.fw_build = build
        self.chip_dev.setToolTip(f"Firmware du DSP : {build}")

    def _maybe_auto_backup(self):
        """Filet de sécurité : au 1er chargement d'une session, si aucune sauvegarde de moins de 7 jours
        n'existe, enregistre une sauvegarde complète du DSP en tâche de fond."""
        if getattr(self, "_auto_bak_done", False) or not self.ctl.connected or not self.settings.value("backup/auto", True, type=bool):
            return
        self._auto_bak_done = True
        import time as _t

        from PySide6.QtCore import QTimer

        from .pages_tools import DOCS
        bak = DOCS / "Sauvegardes"; bak.mkdir(parents=True, exist_ok=True)
        if any(_t.time() - f.stat().st_mtime < 7 * 86400 for f in bak.glob("*.json")):
            return

        def done(data):
            if isinstance(data, Exception):
                return
            import json as _j
            fn = bak / f"DSP4x4 {_t.strftime('%Y-%m-%d %H-%M-%S')} (auto).json"
            fn.write_text(_j.dumps(data, indent=1), encoding="utf-8")
            self.ctl.reload()
            self.toast("ok", f"Sauvegarde automatique enregistrée : {fn.name}")
            self.backup_to_nas(fn)
        QTimer.singleShot(2000, lambda: self.ctl.job(lambda dev: dev.full_backup(), done))

    def backup_to_nas(self, local_path):
        """Copie optionnelle d'une sauvegarde vers un dossier réseau (NAS). Sans effet si non configuré."""
        dest = self.settings.value("backup/nas", "")
        if not dest:
            return
        import shutil
        from pathlib import Path as _P
        try:
            d = _P(dest); d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(local_path), str(d / _P(str(local_path)).name))
            self.toast("ok", f"Copie réseau : {d}")
        except Exception as e:  # noqa: BLE001
            self.toast("warn", f"Copie réseau impossible : {e}")

    def _conn(self, ok, info):
        self._conn_state = (ok, info)
        self._conn_text()
        if ok:
            self.toast("ok", f"Connecté à {info}")

    def _conn_text(self):
        st = getattr(self, "_conn_state", None)
        if st is None:
            return
        ok, info = st
        col = self.theme.ok if ok else self.theme.danger
        short = getattr(self, "_compact", 0) >= 3
        txt = (("USB" if short else f"{info} · USB") if ok else ("Absent" if short else "DSP non connecté"))
        self.chip_dev.setText(f"<span style='color:{col}'>●</span> " + txt)
        self.chip_dev.setToolTip(f"{info} · USB" if ok else "DSP non connecté")

    def _names(self, names):
        self.names = names
        self._slot(self.slot)

    def _slot(self, s):
        self.slot = s
        self._publish_state()
        n = "Preset d'usine" if s == 0 else (self.names[s] if s < len(self.names) else "")
        lvl = getattr(self, "_compact", 0)
        self.chip_preset.setText(f"{slot_name(s)}" if lvl >= 4 else (f"{slot_name(s)}  {n}" if lvl >= 2 else f"Preset  {slot_name(s)}  {n}"))
        self.chip_preset.setToolTip(f"Preset {slot_name(s)} {n} — aller aux presets")
        self.pages["console"].banner_info(preset=f"{slot_name(s)} {n}".strip())

    def _master_ui(self, db, muted):
        self.vol.setText(f"{db:+.1f} dB")
        self.b_vmute.setChecked(muted)
        self.pages["console"].banner_info(vol=db, muted=muted)
        self._refresh_timer.start()

    def _progress(self, n, total, text):
        self.prog_bar.setVisible(n < total)
        self.prog_bar.setRange(0, total); self.prog_bar.setValue(n); self.prog_bar.setFormat(f"{text} %v/%m")
        self.prog_bar.move(self.width() - 340, self.height() - 40)

    def toast(self, level, text):
        col = {"ok": self.theme.ok, "warn": self.theme.warn, "error": self.theme.danger}.get(level, self.theme.accent)
        self.toast_lbl.setText(text)
        self.toast_lbl.setStyleSheet(f"background:{self.theme.panel2}; border:1px solid {col}; border-left:4px solid {col};"
                                     f"border-radius:8px; padding:10px 16px; color:{self.theme.text};")
        self.toast_lbl.adjustSize()
        self.toast_lbl.move((self.width() - self.toast_lbl.width()) // 2, self.height() - self.toast_lbl.height() - 24)
        self.toast_lbl.show(); self.toast_lbl.raise_()
        self.toast_timer.start()

    def _store_dialog(self):
        slot = self.slot if self.slot else 1
        items = [f"{slot_name(s)}  {self.names[s] if s < len(self.names) else ''}" for s in range(1, 31)]
        it, ok = QInputDialog.getItem(self, "Enregistrer dans le DSP", "Emplacement :", items, slot - 1, False)
        if not ok:
            return
        s = items.index(it) + 1
        name, ok = QInputDialog.getText(self, "Enregistrer dans le DSP", "Nom (14 caractères) :", text=self.ctl.prog.name[:14])
        if ok and name.strip():
            self.ctl.store(s, name.strip()[:14])
            self._slot(s)

    # ------------------------------------------------------------- thème
    def set_theme(self, name):
        new = THEMES[name]
        structural = (new.family, new.scale, new.nav, new.banner, new.font) != \
                     (self.theme.family, self.theme.scale, self.theme.nav, self.theme.banner, self.theme.font)
        if structural:
            self.settings.setValue("theme", name)
            self.toast("info", f"Application du style « {name} »…")
            QTimer.singleShot(150, self.restart)
            return
        self.theme = new
        Themed.theme = self.theme
        self.settings.setValue("theme", name)
        QApplication.instance().setStyleSheet(qss(self.theme))
        self.setWindowIcon(app_icon(self.theme.accent))
        self.logo.setPixmap(app_icon(self.theme.accent).pixmap(26, 26))
        self.update()
        for w in self.findChildren(QWidget):
            w.update()
        self.refresh_all()

    def restart(self):
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        self.close()
        QProcess.startDetached(sys.executable, args)
        QApplication.instance().quit()

    # ------------------------------------------------------- intégrations
    def set_knob(self, on):
        self.settings.setValue("knob/enabled", on)
        self.knob.start() if on else self.knob.stop()

    def _mqtt_cmd(self, kind, value):
        try:
            if kind == "volume":
                self.master.set_db(float(value))
            elif kind == "mute":
                self.master.set_mute(value.upper() in ("ON", "1", "TRUE"))
            elif kind == "preset":
                s = 0 if value == "F00" else int(value.lstrip("U"))
                self.ctl.recall(s)
        except ValueError:
            pass
        self._publish_state()

    # ------------------------------------------------- historique / mises à jour
    def history_dir(self):
        from .pages_tools import DOCS
        return DOCS / "Historique"

    def _archive(self, slot, prog):
        try:
            history.save(self.history_dir(), prog, slot, [self.display_name(ch) for ch in range(8)])
        except OSError as e:
            crash.log.warning("historique : %s", e)

    def _update_available(self, ver, notes, asset):
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(QMessageBox.Information, "Mise à jour disponible",
                          f"DSP4x4 Studio {ver} est disponible (version actuelle {__version__}).\n\n"
                          "L'installation ferme l'appli, met à jour sans rien demander puis la relance. "
                          "Réglages et presets sont conservés.", parent=self)
        box.setDetailedText(notes)
        b_ok = box.addButton("Installer maintenant", QMessageBox.AcceptRole)
        b_skip = box.addButton("Ignorer cette version", QMessageBox.DestructiveRole)
        box.addButton("Plus tard", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_ok:
            self.toast("info", f"Téléchargement de la version {ver}…")
            self.updater.download(asset)
        elif box.clickedButton() is b_skip:
            self.settings.setValue("update/skip", ver)

    def _install_update(self, path):
        crash.log.info("mise à jour : lancement de %s", path)
        self.close()                                 # ferme proprement (générateur coupé, USB libéré)
        run_installer(path)
        QApplication.instance().quit()

    def _signal_ui(self, on):
        self.chip_sig.setVisible(on)

    def _names_to_dsp(self):
        """Noms donnés sur ce PC mais pas encore dans le DSP (voies restées à leur nom d'usine) : on les y écrit."""
        prog = self.ctl.prog
        for ch, c in enumerate(prog.inputs + prog.outputs):
            pc = self.settings.value(f"names/{ch}", "")
            if pc and c.name == (P.IN_NAMES + P.OUT_NAMES)[ch] and pc != c.name:
                from .edit import dsp_name
                n = dsp_name(pc)
                for p in (prog, getattr(self.ctl, "_committed", None)):     # pas une modification à annuler
                    if p is not None:
                        (p.inputs + p.outputs)[ch].name = n
                self.ctl.write(("name", ch), "set_channel_name", ch, n)

    def _clip(self, ch, lv):
        name = self.display_name(ch) if ch >= 0 else "une entrée"
        msg = f"Saturation sur {name} ({lv:+.1f} dBFS) : baisse le gain ou le niveau de la source."
        self.toast("warn", msg)
        if self.tray and self.settings.value("clip/windows", True, type=bool):
            self.tray.showMessage("DSP4x4 Studio — saturation", msg, QSystemTrayIcon.Warning, 6000)
        self.mqtt.publish_clip(True, name, lv)

    def _publish_state(self):
        self.mqtt.publish_state(self.master.db, self.master.muted, self.slot)

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        self.pages["console"].band.stop_listen()
        self.knob.stop(); self.mqtt.stop()
        if self.tray:
            self.tray.hide()
        m = self.pages["measure"]
        if m.an:
            m.an.stop()
        self.ctl.shutdown()
        super().closeEvent(e)


class _Root(QWidget):
    """Fond de fenêtre peint selon le style (dégradés lumineux, joues bois…)."""
    def paintEvent(self, _):
        p = QPainter(self)
        skins.paint_background(p, Themed.theme, self.width(), self.height())
