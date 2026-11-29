"""Regressionstests zur zweiten Prüfung: Aktivitätsdialog und Seite „Aktivitäten“."""

from dataclasses import replace
from datetime import date, time

import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QMessageBox

from balanceos.domaene.kalender import KW
from balanceos.domaene.modell import Aktivitaet
from balanceos.domaene.typen import Aktivitaetsstatus, StandardSchluessel, Wochentag

pytestmark = pytest.mark.gui
HEUTE = date(2026, 11, 18)  # Mittwoch, KW 47/2026
MONTAG = date(2026, 11, 16)
G, D, A = (
    Aktivitaetsstatus.GEPLANT,
    Aktivitaetsstatus.DURCHGEFUEHRT,
    Aktivitaetsstatus.AUSGEFALLEN,
)


@pytest.fixture
def zustand(kontext):
    from balanceos.praesentation.zustand import Zustand

    return Zustand(KW.heute(HEUTE))


def _bid(kontext, schluessel=StandardSchluessel.BEWEGUNG) -> int:
    return kontext.repos.bereiche.nach_schluessel(schluessel).id


def _dialog(qtbot, kontext, zustand, **k):
    from balanceos.praesentation.dialoge.aktivitaet import AktivitaetDialog

    d = AktivitaetDialog(kontext, zustand, **k)
    qtbot.addWidget(d)
    return d


def _fragen_beantworten(monkeypatch, antwort):
    fragen = []

    def ersatz(_parent, titel, text, *_, **__):
        fragen.append((titel, text))
        return antwort

    monkeypatch.setattr(QMessageBox, "question", ersatz)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_k: fragen.append("warnung"))
    return fragen


def _serientermin(kontext, status, **k):
    """Montagsserie ab 2.11.; der Termin am 16.11. erhält ``status`` und die Angaben ``k``."""
    vorlage = Aktivitaet(
        "Yoga", _bid(kontext), date(2026, 11, 2), 60, G, beginn=time(18, 0), ende=time(19, 0)
    )
    serie = kontext.aktivitaeten.serie_anlegen(vorlage, frozenset({Wochentag.MO}), None)
    termin = next(
        t for t in kontext.repos.aktivitaeten.termine_der_serie(serie.id) if t.datum == MONTAG
    )
    termin = kontext.aktivitaeten.speichern(replace(termin, status=status, **k))
    return serie, kontext.aktivitaeten.aktivitaet(termin.id)


# --- A3: „Termin überspringen“ im Dialog nur für geplante Serientermine -----------------------


@pytest.mark.parametrize(
    ("status", "angaben"),
    [(D, {"zufriedenheit": 5, "notiz": "war super"}), (A, {"notiz": "krank"})],
)
def test_dialog_ueberspringen_fuer_nicht_geplanten_termin_verborgen(
    qtbot, kontext, zustand, monkeypatch, status, angaben
):
    serie, termin = _serientermin(kontext, status, **angaben)
    fragen = _fragen_beantworten(monkeypatch, QMessageBox.StandardButton.Yes)
    d = _dialog(qtbot, kontext, zustand, aktivitaet=termin)
    assert d.ueberspringen_knopf.isHidden()
    assert not d.loeschen_knopf.isHidden() and not d.serie_loeschen_knopf.isHidden()
    d._ueberspringen()  # auch ein direkter Aufruf löscht nichts
    assert fragen == []
    gelesen = kontext.aktivitaeten.aktivitaet(termin.id)
    assert gelesen is not None and gelesen.notiz == angaben["notiz"]
    assert MONTAG not in kontext.aktivitaeten.serie(serie.id).ausnahmen


def test_dialog_ueberspringen_fuer_geplanten_termin_aktiv(qtbot, kontext, zustand, monkeypatch):
    serie, termin = _serientermin(kontext, G)
    fragen = _fragen_beantworten(monkeypatch, QMessageBox.StandardButton.Yes)
    d = _dialog(qtbot, kontext, zustand, aktivitaet=termin)
    assert not d.ueberspringen_knopf.isHidden() and d.ueberspringen_knopf.isEnabled()
    d.ueberspringen_knopf.click()
    assert len(fragen) == 1 and "16.11.2026" in fragen[0][1]
    assert kontext.aktivitaeten.aktivitaet(termin.id) is None
    assert MONTAG in kontext.aktivitaeten.serie(serie.id).ausnahmen


def test_dialog_ueberspringen_gesperrt_solange_status_im_dialog_geaendert(qtbot, kontext, zustand):
    """Wer den geplanten Termin gerade als durchgeführt einträgt, überspringt ihn nicht."""
    _, termin = _serientermin(kontext, G)
    d = _dialog(qtbot, kontext, zustand, aktivitaet=termin)
    d.status_feld.setCurrentIndex(d.status_feld.findData(D))
    assert not d.ueberspringen_knopf.isHidden()
    assert not d.ueberspringen_knopf.isEnabled()
    assert "geplant" in d.ueberspringen_knopf.toolTip()
    d.status_feld.setCurrentIndex(d.status_feld.findData(G))
    assert d.ueberspringen_knopf.isEnabled()


def test_seite_und_dialog_nutzen_dasselbe_kriterium():
    from balanceos.praesentation.dialoge import aktivitaet as dialog_modul
    from balanceos.praesentation.seiten import aktivitaeten as seiten_modul

    assert seiten_modul.ueberspringbar is dialog_modul.ueberspringbar


# --- A7: Vorauswahl des Wochentags folgt dem Datum -------------------------------------------


def _gewaehlt(d) -> set[Wochentag]:
    return {t for t, feld in d.wochentag_felder.items() if feld.isChecked()}


def test_vorauswahl_wochentag_folgt_geaendertem_datum(qtbot, kontext, zustand):
    d = _dialog(qtbot, kontext, zustand, datum=MONTAG)
    assert _gewaehlt(d) == {Wochentag.MO}
    d.titel_feld.setText("Kurs")
    d.datum_feld.setDate(QDate(2026, 11, 18))
    d.wiederholen_feld.setChecked(True)
    assert _gewaehlt(d) == {Wochentag.MI}
    d.datum_feld.setDate(QDate(2026, 11, 19))
    assert _gewaehlt(d) == {Wochentag.DO}
    d.datum_feld.setDate(QDate(2026, 11, 18))
    d.enddatum_aktiv.setChecked(True)
    d.enddatum_feld.setDate(QDate(2026, 12, 2))
    assert d.speichern_knopf.isEnabled()
    d.speichern_knopf.click()

    (serie,) = kontext.repos.serien.alle()
    assert serie.wochentage == frozenset({Wochentag.MI})
    tage = [t.datum for t in kontext.repos.aktivitaeten.termine_der_serie(serie.id)]
    assert tage == [date(2026, 11, 18), date(2026, 11, 25), date(2026, 12, 2)]
    assert all(a.serie_id == serie.id for a in kontext.repos.aktivitaeten.alle())


def test_eigene_wochentagsauswahl_bleibt_bei_datumswechsel(qtbot, kontext, zustand):
    d = _dialog(qtbot, kontext, zustand, datum=MONTAG)
    d.wiederholen_feld.setChecked(True)
    d.wochentag_felder[Wochentag.FR].setChecked(True)
    d.datum_feld.setDate(QDate(2026, 11, 18))
    assert _gewaehlt(d) == {Wochentag.MO, Wochentag.FR}


def test_abgewaehlter_wochentag_gilt_als_eigene_auswahl(qtbot, kontext, zustand):
    d = _dialog(qtbot, kontext, zustand, datum=MONTAG)
    d.wiederholen_feld.setChecked(True)
    d.wochentag_felder[Wochentag.MO].setChecked(False)
    d.datum_feld.setDate(QDate(2026, 11, 18))
    assert _gewaehlt(d) == set()
    assert "wochentage" in d._beruehrt


def test_automatische_vorauswahl_zaehlt_nicht_als_beruehrt(qtbot, kontext, zustand):
    d = _dialog(qtbot, kontext, zustand, datum=MONTAG)
    d.datum_feld.setDate(QDate(2026, 11, 18))
    assert "wochentage" not in d._beruehrt


# --- A12/B: Seite „Aktivitäten“ -------------------------------------------------------------


@pytest.fixture
def seite(qtbot, kontext, zustand):
    from balanceos.praesentation.seiten.aktivitaeten import AktivitaetenSeite

    s = AktivitaetenSeite(kontext, zustand)
    qtbot.addWidget(s)
    return s


def _speichern(kontext, titel, schluessel=StandardSchluessel.BEWEGUNG, tag=MONTAG):
    return kontext.aktivitaeten.speichern(
        Aktivitaet(titel, _bid(kontext, schluessel), tag, 45, D, beginn=time(23), ende=time(0, 30))
    )


def test_anzahl_einzahl_bei_einer_aktivitaet(kontext, seite):
    _speichern(kontext, "Joggen")
    seite.aktualisieren()
    assert seite.anzahl_label.text() == "1 von 1 Aktivität"


def test_anzahl_richtet_sich_nach_der_gesamtzahl(kontext, seite):
    seite.aktualisieren()
    assert seite.anzahl_label.text() == "0 von 0 Aktivitäten"
    _speichern(kontext, "Joggen")
    _speichern(kontext, "Lesen", StandardSchluessel.PERSOENLICHE_ENTWICKLUNG)
    seite.aktualisieren()
    assert seite.anzahl_label.text() == "2 von 2 Aktivitäten"
    seite.bereich_filter.setCurrentIndex(seite.bereich_filter.findData(_bid(kontext)))
    assert seite.anzahl_label.text() == "1 von 2 Aktivitäten"


def test_anzahl_einzahl_auch_wenn_filter_alles_ausblendet(kontext, seite):
    _speichern(kontext, "Joggen")
    seite.aktualisieren()
    seite.status_filter.setCurrentIndex(seite.status_filter.findData(G))
    assert seite.anzahl_label.text() == "0 von 1 Aktivität"


def _titelspalte(seite) -> int:
    return seite.tabelle.horizontalHeader().sectionSize(3)


def test_titelspalte_bleibt_bei_schmalem_fenster_lesbar(qtbot, kontext, seite):
    """Bleiben neben den übrigen Spalten nur wenige Pixel, schrumpft der Titel nicht darauf."""
    _speichern(
        kontext, "Abendlauf am Fluss mit Freunden", StandardSchluessel.PERSOENLICHE_ENTWICKLUNG
    )
    seite.resize(2400, 400)
    seite.show()
    qtbot.waitExposed(seite)
    seite.aktualisieren()
    kopf = seite.tabelle.horizontalHeader()
    andere = sum(kopf.sectionSize(i) for i in range(kopf.count()) if i != 3)
    # Fenster so schmal machen, dass für den Titel nur noch 40 px übrig wären.
    zu_breit = seite.tabelle.viewport().width() - (andere + 40)
    seite.resize(2400 - zu_breit, 400)
    qtbot.waitUntil(lambda: seite.tabelle.viewport().width() <= andere + 40)
    qtbot.wait(10)
    mindestens = seite.tabelle.fontMetrics().averageCharWidth() * 20
    assert _titelspalte(seite) >= mindestens
    assert seite.tabelle.horizontalScrollBar().maximum() > 0


def test_titelspalte_fuellt_breites_fenster(qtbot, kontext, seite):
    _speichern(kontext, "Joggen")
    seite.resize(1600, 400)
    seite.show()
    qtbot.waitExposed(seite)
    seite.aktualisieren()
    kopf = seite.tabelle.horizontalHeader()
    assert kopf.length() == seite.tabelle.viewport().width()
    assert seite.tabelle.horizontalScrollBar().maximum() == 0
    seite.resize(1800, 400)
    qtbot.wait(10)
    assert kopf.length() == seite.tabelle.viewport().width()
