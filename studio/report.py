"""Fiche d'installation PDF au nom de Davy Eprinchard A.A.M.I."""
from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QSizeF, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from dsp4x4 import protocol as P
from dsp4x4.model import Program

from .theme import THEMES
from .widgets import Themed

COMPANY = "Davy Eprinchard A.A.M.I"


def _e(s) -> str:
    return html.escape(str(s))


def _xo(typ, freq):
    return "—" if typ == 0 else f"{P.XO_TYPES[typ]} · {P.fmt_freq(P.idx_to_freq(freq))}"


def curve_png(out, others, width=1000, height=300, overlays=None, main=True) -> bytes:
    """Courbe de réponse d'une sortie rendue hors écran avec le thème clair (impression)."""
    from .eqgraph import EqGraph
    saved = Themed.theme
    Themed.theme = THEMES["Studio clair"]
    try:
        g = EqGraph()
        g.out, g.others, g.show_nodes, g.selected = out, others, False, None
        g.overlays, g.show_main = overlays or [], main
        g.resize(width, height)
        pm = g.grab()
    finally:
        Themed.theme = saved
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly)
    pm.save(buf, "PNG")
    return bytes(ba)


def build_html(prog: Program, names: list[str], info: dict, curves: dict[int, str] | None = None,
               measures: dict[int, tuple[str, dict]] | None = None) -> str:
    acc = "#4F46E5"
    css = f"""
    body {{ font-family: 'Inter', 'Segoe UI', Arial; font-size: 9.5pt; color: #111827; }}
    h1 {{ font-size: 18pt; margin: 0; color: #111827; }}
    h2 {{ font-size: 12pt; color: {acc}; margin-top: 16px; margin-bottom: 4px; border-bottom: 1px solid #E3E6EB; }}
    h3 {{ font-size: 10.5pt; margin: 10px 0 3px 0; }}
    table {{ border-collapse: collapse; }}
    th {{ background: #F3F4F7; color: #5B6472; font-weight: 600; text-align: left; padding: 4px 6px; }}
    td {{ padding: 3px 6px; border-bottom: 1px solid #EEF0F3; }}
    .muted {{ color: #5B6472; }}
    .c {{ text-align: center; }}
    """
    h = [f"<html><head><style>{css}</style></head><body>"]
    h.append(f"""<table width="100%"><tr>
      <td style="border:0"><h1>Fiche d'installation</h1><span class="muted">Processeur the t.racks DSP 4x4 Mini</span></td>
      <td style="border:0; text-align:right"><b>{_e(info.get('company', COMPANY))}</b><br>
      <span class="muted">{_e(info.get('contact', ''))}</span></td></tr></table>""")
    rows = [("Client", info.get("client", "")), ("Lieu", info.get("place", "")), ("Date", info.get("date", "")),
            ("Appareil", info.get("device", "")), ("Preset", info.get("preset", "")), ("Programme", prog.name),
            ("Volume général", info.get("master", ""))]
    h.append("<h2>Installation</h2><table width='100%'>")
    for k, v in rows:
        if v:
            h.append(f"<tr><td width='22%' class='muted'>{_e(k)}</td><td>{_e(v)}</td></tr>")
    h.append("</table>")

    # routage
    h.append("<h2>Routage</h2><table><tr><th>Sortie</th>" + "".join(f"<th class='c'>{_e(names[i])}</th>" for i in range(4)) + "</tr>")
    for o, c in enumerate(prog.outputs):
        cells = "".join(f"<td class='c'>{'●' if c.matrix >> i & 1 else '·'}</td>" for i in range(4))
        h.append(f"<tr><td><b>{_e(names[4 + o])}</b></td>{cells}</tr>")
    h.append("</table>")

    # entrées
    h.append("<h2>Entrées</h2><table width='100%'><tr><th>Entrée</th><th>Gain</th><th>Gate (seuil)</th><th>Phase</th><th>Mute</th></tr>")
    for i, c in enumerate(prog.inputs):
        gate = "—" if c.gate.threshold == 0 else f"{P.thr_to_db(c.gate.threshold):.1f} dB"
        h.append(f"<tr><td><b>{_e(names[i])}</b></td><td>{P.gain_to_db(c.gain):+.1f} dB</td><td>{gate}</td>"
                 f"<td>{'inversée' if c.phase else 'normale'}</td><td>{'oui' if c.mute else '—'}</td></tr>")
    h.append("</table>")

    # sorties
    h.append("<h2>Sorties</h2><table width='100%'><tr><th>Sortie</th><th>Sources</th><th>Passe-haut</th><th>Passe-bas</th>"
             "<th>Gain</th><th>Délai</th><th>Phase</th><th>Limiteur</th></tr>")
    for o, c in enumerate(prog.outputs):
        src = "+".join(names[i] for i in range(4) if c.matrix >> i & 1) or "—"
        ms = P.samples_to_ms(c.delay)
        cp = c.comp
        comp = "—" if cp.threshold >= 220 else f"{P.thr_to_db(cp.threshold):+.1f} dB, {P.fmt_ratio(cp.ratio)}"
        h.append(f"<tr><td><b>{_e(names[4 + o])}</b>{' (muet)' if c.mute else ''}</td><td>{_e(src)}</td>"
                 f"<td>{_xo(c.hpf_type, c.hpf_freq)}</td><td>{_xo(c.lpf_type, c.lpf_freq)}</td>"
                 f"<td>{P.gain_to_db(c.gain):+.1f} dB</td><td>{ms:.2f} ms<br><span class='muted'>{P.ms_to_meters(ms):.2f} m</span></td>"
                 f"<td>{'inversée' if c.phase else 'normale'}</td><td>{comp}</td></tr>")
    h.append("</table>")

    # égalisation
    h.append("<h2>Égalisation</h2>")
    for o, c in enumerate(prog.outputs):
        used = [(k, b) for k, b in enumerate(c.peq) if not (b.type == 0 and b.gain == 120)]
        h.append(f"<h3>{_e(names[4 + o])}{' — EQ en bypass' if c.eq_bypass else ''}</h3>")
        if curves and o in curves:
            h.append(f"<img src='{curves[o]}' width='560'><br>")
        if measures and o in measures:
            img, res = measures[o]
            d = res["date"]
            h.append(f"<img src='{img}' width='560'><br><span class='muted'>Mesure acoustique du {d[8:10]}/{d[5:7]}/{d[:4]} "
                     f"({res['positions']} position(s) du micro, {res['lo']}–{res['hi']} Hz), cible « {_e(res['target_name'])} » : "
                     f"réponse mesurée et réponse calculée après correction.</span><br>")
        if used:
            h.append("<table><tr><th>Bande</th><th>Type</th><th>Fréquence</th><th>Gain</th><th>Q</th><th></th></tr>")
            for k, b in used:
                g = f"{P.peq_gain_to_db(b.gain):+.1f} dB" if b.type in (0, 1, 2) else "—"
                h.append(f"<tr><td>{k + 1}</td><td>{P.PEQ_TYPES[b.type]}</td><td>{P.fmt_freq(P.idx_to_freq(b.freq))}</td>"
                         f"<td>{g}</td><td>{P.idx_to_q(b.q):.2f}</td><td>{'bypass' if b.bypass else ''}</td></tr>")
            h.append("</table>")
        else:
            h.append("<span class='muted'>Aucune correction.</span>")

    if info.get("notes"):
        h.append("<h2>Remarques</h2><p>" + _e(info["notes"]).replace("\n", "<br>") + "</p>")
    h.append(f"<p class='muted' style='margin-top:18px'>Document établi par {_e(info.get('company', COMPANY))} "
             f"le {_e(info.get('date', ''))} avec DSP4x4 Studio.</p></body></html>")
    return "".join(h)


def write_pdf(path: Path, html_text: str, images: dict[str, bytes]) -> None:
    doc = QTextDocument()
    for name, data in images.items():
        from PySide6.QtGui import QImage
        img = QImage(); img.loadFromData(data, "PNG")
        doc.addResource(QTextDocument.ImageResource, QUrl(name), img)
    doc.setHtml(html_text)
    pr = QPrinter(QPrinter.HighResolution)
    pr.setOutputFormat(QPrinter.PdfFormat)
    pr.setOutputFileName(str(path))
    pr.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter))
    pr.setCreator("DSP4x4 Studio")
    pr.setDocName("Fiche d'installation")
    doc.setPageSize(QSizeF(pr.pageRect(QPrinter.Point).size()))
    doc.print_(pr)


class ReportDialog(QDialog):
    def __init__(self, win, docs: Path):
        super().__init__(win)
        self.win, self.docs = win, docs
        s = win.settings
        self.setWindowTitle("Fiche d'installation PDF")
        self.resize(520, 440)
        v = QVBoxLayout(self)
        f = QFormLayout(); v.addLayout(f)
        self.client = QLineEdit(s.value("report/client", ""))
        self.place = QLineEdit(s.value("report/place", ""))
        self.company = QLineEdit(s.value("report/company", COMPANY))
        self.contact = QLineEdit(s.value("report/contact", "davy.aami@gmail.com"))
        self.date = QDateEdit(date.today()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("dd/MM/yyyy")
        self.notes = QPlainTextEdit(); self.notes.setPlaceholderText("Matériel, position des enceintes, réglages de l'ampli…")
        self.curves = QCheckBox("Inclure les courbes de réponse"); self.curves.setChecked(True)
        self.meas = QCheckBox("Inclure les dernières mesures acoustiques (avant / après)"); self.meas.setChecked(True)
        for k, w in (("Client", self.client), ("Lieu", self.place), ("Établie par", self.company), ("Contact", self.contact),
                     ("Date", self.date), ("Remarques", self.notes)):
            f.addRow(k, w)
        f.addRow("", self.curves)
        f.addRow("", self.meas)
        h = QHBoxLayout(); h.addStretch(); v.addLayout(h)
        b = QPushButton("Créer le PDF"); b.setObjectName("primary"); c = QPushButton("Annuler")
        h.addWidget(b); h.addWidget(c)
        b.clicked.connect(self.make); c.clicked.connect(self.reject)

    def info(self) -> dict:
        w = self.win
        return dict(client=self.client.text(), place=self.place.text(), company=self.company.text(), contact=self.contact.text(),
                    date=self.date.date().toString("dd/MM/yyyy"), notes=self.notes.toPlainText(),
                    device=f"the t.racks DSP 4x4 Mini {w.ctl.dev.ident}".strip(),
                    preset=w.chip_preset.text().replace("Preset", "").strip(),
                    master=f"{w.master.db:+.1f} dB" + (" (muet)" if w.master.muted else ""))

    def make(self):
        s = self.win.settings
        for k, w in (("client", self.client), ("place", self.place), ("company", self.company), ("contact", self.contact)):
            s.setValue(f"report/{k}", w.text())
        folder = self.docs / "Fiches"
        folder.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^\w .-]", "", self.client.text()).strip() or "installation"
        default = folder / f"Fiche {safe} {self.date.date().toString('yyyy-MM-dd')}.pdf"
        fn, _ = QFileDialog.getSaveFileName(self, "Enregistrer la fiche", str(default), "PDF (*.pdf)")
        if not fn:
            return
        path = Path(fn)
        make_report(self.win, path, self.info(), self.curves.isChecked(), self.meas.isChecked())
        self.win.toast("ok", f"Fiche enregistrée : {path.name}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.accept()


def make_report(win, path: Path, info: dict, with_curves=True, with_measures=True) -> None:
    prog = win.ctl.prog
    names = [win.display_name(ch) for ch in range(8)]
    images, curves = {}, {}
    if with_curves:
        for o, out in enumerate(prog.outputs):
            key = f"curve{o}.png"
            images[key] = curve_png(out, prog.outputs)
            curves[o] = key
    measures = {}
    if with_measures:
        from .measure import load_results, result_overlays
        light = THEMES["Studio clair"]
        for o, res in load_results().items():
            key = f"measure{o}.png"
            images[key] = curve_png(prog.outputs[o], prog.outputs, overlays=result_overlays(res, light, True), main=False)
            measures[o] = (key, res)
    write_pdf(path, build_html(prog, names, info, curves, measures), images)
