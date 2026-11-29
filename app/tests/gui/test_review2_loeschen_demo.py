"""Regressionstests zur zweiten Prüfung: „Alle Daten löschen“ und Demodaten.

Abgedeckt sind ungespeicherte Reflexionen beim Löschen aller Daten (A2), die Meldung
nach dem Laden der Demodaten (A10), die Einzahl beim Entfernen (A12) und der
Hinweistext an der gesperrten Schaltfläche des Löschdialogs (A8).
"""

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from balanceos.domaene.kalender import KW
from balanceos.domaene.modell import Aktivitaet
from balanceos.domaene.typen import Aktivitaetsstatus
from balanceos.domaene.typen import StandardSchluessel as S

pytestmark = pytest.mark.gui
KW46 = KW(2026, 46)
KW47 = KW(2026, 47)
SB = QMessageBox.StandardButton
DASHBOARD = 0
REFLEXION = 4
EINSTELLUNGEN = 6


@pytest.fixture
def zustand():
    """Oberflächenzustand mit KW 47/2026 als gewählter Woche."""
    from balanceos.praesentation.zustand import Zustand

    return Zustand(KW47)


@pytest.fixture
def fragen(monkeypatch):
    """Ersetzt QMessageBox.question; ``fragen.antwort`` legt die gewählte Schaltfläche fest."""

    class Fragen(list):
        """Gesammelte Rückfragetexte mit der vorgegebenen Antwort."""

        antwort = SB.Discard

    gesammelt = Fragen()

    def ersatz(_parent, _titel, text, *_a, **_k):
        """Merkt sich den Text und liefert die vorgegebene Antwort."""
        gesammelt.append(text)
        return gesammelt.antwort

    monkeypatch.setattr(QMessageBox, "question", ersatz)
    return gesammelt


@pytest.fixture
def meldungen(monkeypatch):
    """Ersetzt QMessageBox.information und .warning und sammelt die Texte."""
    gesammelt: list[str] = []

    def ersatz(_parent, _titel, text, *_a, **_k):
        """Merkt sich den Text und bestätigt mit OK."""
        gesammelt.append(text)
        return SB.Ok

    monkeypatch.setattr(QMessageBox, "information", ersatz)
    monkeypatch.setattr(QMessageBox, "warning", ersatz)
    return gesammelt


@pytest.fixture
def fenster(qtbot, kontext, zustand, fragen, meldungen):
    """Hauptfenster auf der Seite „Reflexion“; beim Aufräumen wird „Verwerfen“ gewählt."""
    from balanceos.praesentation.hauptfenster import Hauptfenster

    def verwerfen(_fenster) -> None:
        """Beantwortet eine Rückfrage beim Aufräumen mit „Verwerfen“."""
        fragen.antwort = SB.Discard

    f = Hauptfenster(kontext, zustand)
    qtbot.addWidget(f, before_close_func=verwerfen)
    f.show()
    f.zeige_seite(REFLEXION)
    return f


def _alles_loeschen(qtbot, kontext, fenster) -> None:
    """Löscht über den Dialog alle Daten, wie aus den Einstellungen heraus."""
    from balanceos.praesentation.dialoge.loeschen import LoeschenDialog

    fenster.zeige_seite(EINSTELLUNGEN)
    d = LoeschenDialog(kontext, fenster.zustand, fenster.seiten[EINSTELLUNGEN])
    qtbot.addWidget(d)
    d.eingabe.setText("LÖSCHEN")
    d.loeschen_knopf.click()
    for _ in range(3):
        QApplication.processEvents()


# --- A2: „Alle Daten löschen“ bei ungespeicherter Reflexion ----------------------------------


def test_a2_loeschen_verwirft_ungespeicherte_reflexion_derselben_woche(
    qtbot, kontext, fenster, fragen
):
    seite = fenster.seiten[REFLEXION]
    seite.antwort_felder[0].setPlainText("Private Notiz KW 47")
    seite.stimmung.setze(2)
    fragen.antwort = SB.Save
    _alles_loeschen(qtbot, kontext, fenster)
    assert fragen == [], "nach ausdrücklichem Löschen keine Rückfrage"
    assert kontext.reflexion.reflexion(KW47) is None
    fenster.zeige_seite(REFLEXION)
    assert [f.toPlainText() for f in seite.antwort_felder] == ["", "", ""]
    assert seite.stimmung.wert() is None
    assert seite.kw_label.text() == KW47.zeitraum_text()


def test_a2_loeschen_verwirft_ungespeicherte_reflexion_anderer_woche(
    qtbot, kontext, fenster, fragen
):
    seite = fenster.seiten[REFLEXION]
    fenster.zurueck_knopf.click()
    seite.antwort_felder[0].setPlainText("Private Notiz KW 46")
    fragen.antwort = SB.Save
    _alles_loeschen(qtbot, kontext, fenster)
    assert fragen == []
    assert kontext.reflexion.reflexion(KW46) is None
    assert kontext.reflexion.reflexion(KW47) is None
    assert fenster.zustand.kw == KW47, "nach dem Löschen gilt die aktuelle Woche"
    fenster.zeige_seite(REFLEXION)
    assert seite.antwort_felder[0].toPlainText() == ""
    assert seite.kw_label.text() == KW47.zeitraum_text()


def test_a2_loeschen_bei_abbrechen_als_antwort_bleibt_nicht_in_alter_woche(
    qtbot, kontext, fenster, fragen
):
    seite = fenster.seiten[REFLEXION]
    fenster.zurueck_knopf.click()
    seite.antwort_felder[0].setPlainText("Private Notiz KW 46")
    fragen.antwort = SB.Cancel
    _alles_loeschen(qtbot, kontext, fenster)
    assert fragen == []
    assert fenster.zustand.kw == KW47
    assert fenster.kw_label.text() == KW47.zeitraum_text()


def test_a2_nach_loeschen_kein_ungespeicherter_stand_beim_schliessen(
    qtbot, kontext, fenster, fragen
):
    fenster.seiten[REFLEXION].antwort_felder[0].setPlainText("Private Notiz")
    fragen.antwort = SB.Save
    _alles_loeschen(qtbot, kontext, fenster)
    assert fenster.close()
    assert fragen == []
    assert kontext.reflexion.reflexion(KW47) is None


# --- A10: Meldung nach dem Laden der Demodaten nennt die angezeigte Woche ---------------------


def test_a10_demodaten_meldung_nennt_angezeigte_woche_bei_abbrechen(
    kontext, fenster, fragen, meldungen
):
    from balanceos.praesentation.dialoge.demodaten import demodaten_laden

    fenster.seiten[REFLEXION].antwort_felder[0].setPlainText("Entwurf")
    fenster.zeige_seite(EINSTELLUNGEN)
    fragen.antwort = SB.Cancel
    assert demodaten_laden(kontext, fenster.zustand, fenster)
    for _ in range(3):
        QApplication.processEvents()
    assert len(fragen) == 1
    assert fenster.zustand.kw == KW47
    assert "Angezeigt wird KW 46" not in meldungen[0]
    assert "KW 47" in meldungen[0]


def test_a10_demodaten_meldung_nennt_vorwoche_nach_verwerfen(kontext, fenster, fragen, meldungen):
    from balanceos.praesentation.dialoge.demodaten import demodaten_laden

    fenster.seiten[REFLEXION].antwort_felder[0].setPlainText("Entwurf")
    fenster.zeige_seite(EINSTELLUNGEN)
    fragen.antwort = SB.Discard
    assert demodaten_laden(kontext, fenster.zustand, fenster)
    for _ in range(3):
        QApplication.processEvents()
    assert fenster.zustand.kw == KW46
    assert "Angezeigt wird KW 46." in meldungen[0]


# --- A12: Einzahl beim Entfernen der Demodaten ----------------------------------------------


def test_a12_eine_demo_aktivitaet_entfernt_in_einzahl(qtbot, kontext, zustand, meldungen):
    from balanceos.praesentation.dialoge.demodaten import DemodatenDialog

    bereich = kontext.repos.bereiche.nach_schluessel(S.BEWEGUNG).id
    kontext.repos.aktivitaeten.speichern(
        Aktivitaet(
            "Laufen", bereich, KW47.montag(), 30, Aktivitaetsstatus.DURCHGEFUEHRT, ist_demo=True
        )
    )
    d = DemodatenDialog(kontext, zustand)
    qtbot.addWidget(d)
    assert d.entfernen_option.isChecked()
    d.ausfuehren_knopf.click()
    assert meldungen == ["1 Demo-Aktivität entfernt."]


def test_a12_mehrere_demo_aktivitaeten_in_mehrzahl(qtbot, kontext, zustand, meldungen):
    from balanceos.praesentation.dialoge.demodaten import DemodatenDialog

    anzahl = kontext.daten.demodaten_laden()
    d = DemodatenDialog(kontext, zustand)
    qtbot.addWidget(d)
    d.ausfuehren_knopf.click()
    assert meldungen == [f"{anzahl} Demo-Aktivitäten entfernt."]


# --- A8: Hinweistext an der gesperrten Schaltfläche des Löschdialogs ------------------------


def test_a8_gesperrte_loeschschaltflaeche_nennt_offenes_feld(qtbot, kontext, zustand):
    from balanceos.praesentation.dialoge.loeschen import LoeschenDialog

    d = LoeschenDialog(kontext, zustand)
    qtbot.addWidget(d)
    assert not d.loeschen_knopf.isEnabled()
    hinweis = d.loeschen_knopf.toolTip()
    assert "Noch nicht gültig" in hinweis and "LÖSCHEN" in hinweis
    d.eingabe.setText("löschen")
    assert "Noch nicht gültig" in d.loeschen_knopf.toolTip()
    d.eingabe.setText("LÖSCHEN")
    assert d.loeschen_knopf.isEnabled()
    assert "Noch nicht gültig" not in d.loeschen_knopf.toolTip()
    d.eingabe.setText("LÖSCHE")
    assert "Noch nicht gültig" in d.loeschen_knopf.toolTip()


def test_a8_enter_im_loeschdialog_bricht_weiterhin_ab(qtbot, kontext, zustand):
    from balanceos.praesentation.dialoge.loeschen import LoeschenDialog

    d = LoeschenDialog(kontext, zustand)
    qtbot.addWidget(d)
    assert d.abbrechen_knopf.isDefault()
    assert not d.loeschen_knopf.autoDefault()
