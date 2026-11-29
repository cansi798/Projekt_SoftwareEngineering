"""Regressionstests zum zweiten Review der Oberfläche.

Abgedeckt sind abgeschnittene Inhalte ohne horizontale Bildlaufleiste (A4), das „&“ in der
Statistik-Legende (A5), die Abweichung Ist − Soll im Dashboard (A6), die Wochenansicht mit
deaktivierten Bereichen (A11), Hinweistexte an gesperrten Hauptaktionen (A8) und die
Einzahl in der Exportmeldung (A12).
"""

from dataclasses import replace
from datetime import date, time
from decimal import Decimal

import pytest
from PySide6.QtCore import QDate
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QScrollArea, QTabWidget, QWidget

from balanceos.domaene.kalender import KW
from balanceos.domaene.modell import Aktivitaet, Bereichsbewertung
from balanceos.domaene.typen import Aktivitaetsstatus, Bereichstyp
from balanceos.domaene.typen import StandardSchluessel as S

pytestmark = pytest.mark.gui
KW46 = KW(2026, 46)
KW47 = KW(2026, 47)
D = Aktivitaetsstatus.DURCHGEFUEHRT


@pytest.fixture
def zustand():
    """Zustand mit KW 47/2026 als gewählter Woche."""
    from balanceos.praesentation.zustand import Zustand

    return Zustand(KW47)


def _id(kontext, schluessel) -> int:
    """Kennung eines Standardbereichs."""
    return kontext.repos.bereiche.nach_schluessel(schluessel).id


def _warten() -> None:
    """Lässt Qt anstehende Layout- und Größenereignisse abarbeiten."""
    for _ in range(3):
        QApplication.processEvents()


# --- A4: Inhalte bleiben über Bildlaufleisten erreichbar -----------------------------------


def test_a4_scrollbereich_zeigt_horizontale_leiste_bei_bedarf(qtbot):
    from balanceos.praesentation.seiten.basis import scrollbar

    breit = QWidget()
    breit.setMinimumSize(800, 100)
    bereich = scrollbar(breit)
    qtbot.addWidget(bereich)
    bereich.resize(400, 300)
    bereich.show()
    _warten()
    assert bereich.horizontalScrollBar().isVisible()
    assert bereich.horizontalScrollBar().maximum() >= 800 - bereich.viewport().width()
    bereich.resize(1000, 300)
    _warten()
    assert not bereich.horizontalScrollBar().isVisible()
    assert breit.width() == bereich.viewport().width()  # füllt die Breite, nicht breiter


def _abgeschnitten(seite) -> list[str]:
    """Sichtbare Scrollbereiche, deren Inhalt breiter ist, ohne dass eine Leiste erscheint."""
    befunde = []
    for sa in seite.findChildren(QScrollArea):
        if not sa.isVisible() or sa.widget() is None:
            continue
        zu_breit = sa.widget().width() - sa.viewport().width()
        if zu_breit > 0 and not sa.horizontalScrollBar().isVisible():
            befunde.append(f"{seite.titel}: {zu_breit} px abgeschnitten")
    return befunde


def _alle_seiten(fenster) -> list[str]:
    """Prüft alle Seiten und Reiter des Hauptfensters auf abgeschnittene Inhalte."""
    befunde = []
    for nr, seite in enumerate(fenster.seiten):
        fenster.zeige_seite(nr)
        _warten()
        reiter = seite.findChildren(QTabWidget)
        for r in range(reiter[0].count()) if reiter else [None]:
            if r is not None:
                reiter[0].setCurrentIndex(r)
                _warten()
            befunde += _abgeschnitten(seite)
    return befunde


@pytest.mark.parametrize("groesse", [(960, 520), (1024, 600), (1280, 720)])
def test_a4_kein_inhalt_rechts_abgeschnitten(qtbot, kontext, groesse):
    from balanceos.praesentation.hauptfenster import Hauptfenster
    from balanceos.praesentation.zustand import Zustand

    kontext.daten.demodaten_laden()
    f = Hauptfenster(kontext, Zustand(KW46))
    qtbot.addWidget(f)
    f.resize(*groesse)
    f.show()
    _warten()
    assert _alle_seiten(f) == []


# --- A5: „&“ in der Legende der Statistik ---------------------------------------------------


def test_a5_legende_zeigt_kaufmaennisches_und_woertlich(qtbot):
    from balanceos.praesentation.widgets.liniendiagramm import Liniendiagramm

    d = Liniendiagramm()
    qtbot.addWidget(d)
    d.setze_reihen(["KW 47"], [("Kunst & Kultur", "#1C7ED6", [50])])
    feld = d.legende_felder["Kunst & Kultur"]
    assert feld.text() == "Kunst && Kultur"
    assert QKeySequence.mnemonic(feld.text()).isEmpty()  # kein Tastenkürzel, „&“ sichtbar
    assert d.sichtbare_reihen() == ["Kunst & Kultur"]


# --- A6: Abweichung passt zu den angezeigten gerundeten Werten ------------------------------


def _bewertung(ist: float, soll: float) -> Bereichsbewertung:
    """Bewertung mit Ist und Soll; Zielerfüllung nur bei festgelegtem Soll."""
    return Bereichsbewertung(1, ist, soll, 0.5 if soll > 0 else None, None, None, ist - soll)


@pytest.mark.parametrize(
    ("minuten", "soll", "balken", "erwartet"),
    [
        (45, 3, "0,8 / 3 h", "−2,2 h"),  # bisher −2,3 h aus 0,75 − 3
        (183, 3, "3,1 / 3 h", "+0,1 h"),  # bisher 0 h aus 3,05 − 3
        (180, 3, "3 / 3 h", "0 h"),
        (90, 3, "1,5 / 3 h", "−1,5 h"),
        (2760, 40, "46 / 40 h", "+6 h"),
    ],
)
def test_a6_abweichung_aus_angezeigten_werten(qtbot, minuten, soll, balken, erwartet):
    from balanceos.praesentation.seiten.dashboard import abweichung_text
    from balanceos.praesentation.widgets.soll_ist_balken import SollIstBalken

    bw = _bewertung(minuten / 60, soll)
    b = SollIstBalken()
    qtbot.addWidget(b)
    b.setze(bw, Bereichstyp.MINDESTZIEL, "#1C7ED6")
    assert b.text() == balken
    assert abweichung_text(bw) == erwartet


def _zahl(text: str) -> Decimal:
    """Wandelt „−2,2“ oder „+0,1“ in eine Dezimalzahl."""
    return Decimal(text.replace("−", "-").replace("+", "").replace(",", "."))


def test_a6_anzeige_ist_minus_anzeige_soll_gleich_abweichung(qtbot):
    from balanceos.praesentation.seiten.dashboard import abweichung_text
    from balanceos.praesentation.widgets.soll_ist_balken import SollIstBalken

    b = SollIstBalken()
    qtbot.addWidget(b)
    for soll in (0.5, 3, 7.5, 40):
        for minuten in range(0, 3000, 1):
            bw = _bewertung(minuten / 60, soll)
            b.setze(bw, Bereichstyp.MINDESTZIEL, "#1C7ED6")
            ist_text, soll_text = b.text().removesuffix(" h").split(" / ")
            abweichung = abweichung_text(bw).removesuffix(" h")
            assert _zahl(abweichung) == _zahl(ist_text) - _zahl(soll_text), (minuten, soll)


def test_a6_ohne_soll_bleibt_strich():
    from balanceos.praesentation.seiten.dashboard import abweichung_text

    assert abweichung_text(_bewertung(2, 0)) == "–"


# --- A11: Wochenansicht mit deaktiviertem Bereich (GR14) ------------------------------------


def _woche(qtbot, kontext, kw):
    """Wochenseite für ``kw``, bereits geladen."""
    from balanceos.praesentation.seiten.woche import WocheSeite
    from balanceos.praesentation.zustand import Zustand

    seite = WocheSeite(kontext, Zustand(kw))
    qtbot.addWidget(seite)
    seite.resize(1000, 800)
    seite.aktualisieren()
    return seite


def _deaktivierte_familie_mit_eintrag(kontext) -> int:
    """Bewegung 90 min und Familie 60 min am 16.11., danach Familie deaktiviert."""
    bewegung, familie = _id(kontext, S.BEWEGUNG), _id(kontext, S.FAMILIE)
    tag = date(2026, 11, 16)
    for titel, bid, minuten, beginn, ende in (
        ("Joggen", bewegung, 90, time(7), time(8, 30)),
        ("Spielen", familie, 60, time(18), time(19)),
    ):
        kontext.repos.aktivitaeten.speichern(
            Aktivitaet(titel, bid, tag, minuten, D, beginn=beginn, ende=ende)
        )
    kontext.stammdaten.speichern(replace(kontext.stammdaten.bereich(familie), aktiv=False))
    return familie


def test_a11_woche_zaehlt_nur_aktive_bereiche_wie_dashboard(qtbot, kontext):
    _deaktivierte_familie_mit_eintrag(kontext)
    seite = _woche(qtbot, kontext, KW47)
    assert seite.summe_label.text().startswith("2 Aktivitäten · 1,5 h durchgeführt")
    ist = sum(bw.ist_stunden for bw in kontext.auswertung.wochenbewertung(KW47).bereiche)
    assert ist == pytest.approx(1.5)


def test_a11_legende_kennzeichnet_deaktivierten_bereich_mit_bloecken(qtbot, kontext):
    from PySide6.QtGui import QTextDocument

    familie = _deaktivierte_familie_mit_eintrag(kontext)
    seite = _woche(qtbot, kontext, KW47)
    doc = QTextDocument()
    doc.setHtml(seite.legende.text())
    legende = doc.toPlainText()
    assert "Familie (deaktiviert)" in legende
    assert "Bewegung" in legende and "Bewegung (deaktiviert)" not in legende
    assert len(seite.kalender.bloecke()) == 2  # der Block der Familie bleibt sichtbar
    # Ohne Einträge in der Woche erscheint der deaktivierte Bereich nicht in der Legende.
    leer = _woche(qtbot, kontext, KW46)
    doc.setHtml(leer.legende.text())
    assert "Familie" not in doc.toPlainText()
    assert kontext.stammdaten.bereich(familie).aktiv is False


# --- A8: Hinweistext an der gesperrten Hauptaktion ------------------------------------------


def test_a8_lebensbereich_speichern_nennt_offene_felder(qtbot, kontext, zustand):
    from balanceos.praesentation.dialoge.lebensbereich import LebensbereichDialog

    d = LebensbereichDialog(kontext, zustand)
    qtbot.addWidget(d)
    assert not d.speichern_knopf.isEnabled()
    assert d.speichern_knopf.toolTip() == "Noch nicht gültig: Name"
    d.name_feld.setText("Musik")
    d.soll_feld.setValue(168)  # Summe aller aktiven Bereiche über 168 h
    assert not d.speichern_knopf.isEnabled()
    assert d.speichern_knopf.toolTip() == "Noch nicht gültig: Summe der Soll-Stunden"
    d.soll_feld.setValue(1)
    assert d.speichern_knopf.isEnabled()
    assert d.speichern_knopf.toolTip() == "Speichern (Enter)"


def test_a8_export_nennt_ungueltigen_zeitraum(qtbot, kontext, zustand):
    from balanceos.praesentation.dialoge.export import ExportDialog

    d = ExportDialog(kontext, zustand)
    qtbot.addWidget(d)
    assert d.exportieren_knopf.toolTip() == "Exportieren (Enter)"
    d.bis_feld.setDate(QDate(2026, 11, 1))
    assert not d.exportieren_knopf.isEnabled()
    assert d.exportieren_knopf.toolTip() == "Noch nicht gültig: Zeitraum (bis vor von)"
    d.json_option.setChecked(True)
    assert d.exportieren_knopf.toolTip() == "Exportieren (Enter)"


# --- A12: Einzahl in der Exportmeldung -----------------------------------------------------


def test_a12_export_meldet_eine_aktivitaet_in_der_einzahl(
    qtbot, kontext, zustand, tmp_path, monkeypatch
):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from balanceos.praesentation.dialoge.export import ExportDialog

    kontext.repos.aktivitaeten.speichern(
        Aktivitaet("Joggen", _id(kontext, S.BEWEGUNG), date(2026, 11, 16), 30, D)
    )
    meldungen = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: meldungen.append(a[2]))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "x.csv"), "")
    )
    d = ExportDialog(kontext, zustand)
    qtbot.addWidget(d)
    d.exportieren_knopf.click()
    assert meldungen[0].startswith("1 Aktivität exportiert.")


def test_a12_export_meldet_mehrere_in_der_mehrzahl(qtbot, kontext, zustand, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from balanceos.praesentation.dialoge.export import ExportDialog

    meldungen = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: meldungen.append(a[2]))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "x.csv"), "")
    )
    d = ExportDialog(kontext, zustand)
    qtbot.addWidget(d)
    d.exportieren_knopf.click()
    assert meldungen[0].startswith("0 Aktivitäten exportiert.")
