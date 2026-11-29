"""Regressionstests zur zweiten Prüfung: Wochenreflexion ohne Datenverlust.

Abgedeckt sind die Rückfrage beim Programmende (A1) und die Erkennung ungespeicherter
Änderungen als Abweichung vom zuletzt geladenen oder gespeicherten Stand (B).
"""

import pytest
from PySide6.QtWidgets import QMessageBox

from balanceos.domaene.kalender import KW

pytestmark = pytest.mark.gui
KW46 = KW(2026, 46)
KW47 = KW(2026, 47)
SB = QMessageBox.StandardButton
REFLEXION = 4
"""Index der Seite „Reflexion“ in der Seitenleiste."""
RUECKFRAGE = (
    f"Die Reflexion für {KW47.label()} ist noch nicht gespeichert."
    " Möchten Sie die Änderungen speichern?"
)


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
def warnungen(monkeypatch):
    """Ersetzt QMessageBox.warning und sammelt die Meldungstexte."""
    gesammelt: list[str] = []

    def ersatz(_parent, _titel, text, *_a, **_k):
        """Merkt sich den Text und bestätigt mit OK."""
        gesammelt.append(text)
        return SB.Ok

    monkeypatch.setattr(QMessageBox, "warning", ersatz)
    return gesammelt


@pytest.fixture
def reflexion(qtbot, kontext, zustand):
    """Sichtbare Reflexion-Seite ohne Hauptfenster."""
    from balanceos.praesentation.seiten.reflexion import ReflexionSeite

    s = ReflexionSeite(kontext, zustand)
    qtbot.addWidget(s)
    s.show()
    return s


@pytest.fixture
def fenster(qtbot, kontext, zustand, fragen, warnungen):
    """Hauptfenster auf der Seite „Reflexion“.

    Vor dem Schließen durch pytest-qt wird „Verwerfen“ gewählt, damit eine noch offene
    Rückfrage den Testlauf nie aufhält.
    """
    from balanceos.praesentation.hauptfenster import Hauptfenster

    def verwerfen(_fenster) -> None:
        """Beantwortet eine Rückfrage beim Aufräumen mit „Verwerfen“."""
        fragen.antwort = SB.Discard

    f = Hauptfenster(kontext, zustand)
    qtbot.addWidget(f, before_close_func=verwerfen)
    f.show()
    f.zeige_seite(REFLEXION)
    return f


# --- A1: Rückfrage beim Programmende -------------------------------------------------------


def test_a1_schliessen_ohne_aenderung_fragt_nicht(fenster, fragen):
    assert fenster.close()
    assert fragen == []


def test_a1_schliessen_nach_speichern_fragt_nicht(fenster, fragen):
    seite = fenster.seiten[REFLEXION]
    seite.antwort_felder[0].setPlainText("Gespeichert")
    seite.speichern_knopf.click()
    assert fenster.close()
    assert fragen == []


def test_a1_schliessen_fragt_und_speichert(kontext, fenster, fragen):
    seite = fenster.seiten[REFLEXION]
    seite.antwort_felder[0].setPlainText("Gut gelungen")
    seite.stimmung.setze(4)
    fragen.antwort = SB.Save
    assert fenster.close()
    assert fragen == [RUECKFRAGE], "dieselbe Rückfrage wie beim Wochenwechsel"
    r = kontext.reflexion.reflexion(KW47)
    assert r is not None and r.antworten == ("Gut gelungen", "", "") and r.stimmung == 4


def test_a1_schliessen_fragt_und_verwirft(kontext, fenster, fragen):
    fenster.seiten[REFLEXION].antwort_felder[0].setPlainText("Entwurf")
    fragen.antwort = SB.Discard
    assert fenster.close()
    assert len(fragen) == 1
    assert kontext.reflexion.reflexion(KW47) is None


def test_a1_schliessen_abbrechen_laesst_fenster_offen(kontext, fenster, fragen):
    seite = fenster.seiten[REFLEXION]
    seite.antwort_felder[0].setPlainText("Entwurf")
    fragen.antwort = SB.Cancel
    assert not fenster.close()
    assert fenster.isVisible()
    assert seite.antwort_felder[0].toPlainText() == "Entwurf"
    assert kontext.reflexion.reflexion(KW47) is None


def test_a1_schliessen_ignoriert_ereignis_bei_abbrechen(fenster, fragen):
    from PySide6.QtGui import QCloseEvent

    fenster.seiten[REFLEXION].antwort_felder[0].setPlainText("Entwurf")
    fragen.antwort = SB.Cancel
    ereignis = QCloseEvent()
    fenster.closeEvent(ereignis)
    assert not ereignis.isAccepted()


def test_a1_schliessen_fragt_auch_von_anderer_seite(kontext, fenster, fragen):
    fenster.seiten[REFLEXION].antwort_felder[2].setPlainText("Mehr Sport")
    fenster.zeige_seite(0)
    fragen.antwort = SB.Save
    assert fenster.close()
    assert fragen == [RUECKFRAGE]
    assert kontext.reflexion.reflexion(KW47).antworten[2] == "Mehr Sport"


def test_a1_speichern_scheitert_fenster_bleibt_offen(kontext, fenster, fragen, warnungen):
    seite = fenster.seiten[REFLEXION]
    seite.antwort_felder[1].setPlainText("x" * 1001)
    fenster.zeige_seite(0)
    fragen.antwort = SB.Save
    assert not fenster.close()
    assert fenster.isVisible()
    assert len(warnungen) == 1 and "nicht gespeichert" in warnungen[0]
    assert fenster.stapel.currentIndex() == REFLEXION, "die Seite mit dem Fehler wird gezeigt"
    assert seite.antwort_felder[1].toPlainText() == "x" * 1001
    assert kontext.reflexion.reflexion(KW47) is None


# --- B: „ungespeichert“ heißt: abweichend vom geladenen oder gespeicherten Stand -------------


def test_b_getippt_und_wieder_geloescht_fragt_nicht(zustand, reflexion, fragen):
    reflexion.antwort_felder[0].setPlainText("abc")
    reflexion.antwort_felder[0].setPlainText("")
    zustand.setze_kw(KW46)
    assert fragen == []
    assert reflexion.kw_label.text() == KW46.zeitraum_text()


def test_b_zurueck_zum_gespeicherten_text_fragt_nicht(kontext, zustand, fragen, qtbot):
    from balanceos.praesentation.seiten.reflexion import ReflexionSeite

    kontext.reflexion.reflexion_speichern(KW47, ("Alt", "", ""), 3)
    s = ReflexionSeite(kontext, zustand)
    qtbot.addWidget(s)
    s.show()
    s.antwort_felder[0].setPlainText("Neu")
    s.stimmung.setze(5)
    s.antwort_felder[0].setPlainText("Alt")
    s.stimmung.setze(3)
    zustand.setze_kw(KW46)
    assert fragen == []


def test_b_stimmung_gewaehlt_und_zurueckgesetzt_fragt_nicht(zustand, reflexion, fragen):
    reflexion.stimmung.setze(4)
    reflexion.stimmung.setze(None)
    zustand.setze_kw(KW46)
    assert fragen == []


def test_b_nach_speichern_zurueck_zum_neuen_stand_fragt_nicht(zustand, reflexion, fragen):
    reflexion.antwort_felder[0].setPlainText("Erster Stand")
    reflexion.speichern_knopf.click()
    reflexion.antwort_felder[0].setPlainText("Zwischenstand")
    reflexion.antwort_felder[0].setPlainText("Erster Stand")
    zustand.setze_kw(KW46)
    assert fragen == []


def test_b_echte_abweichung_fragt_weiterhin(zustand, reflexion, fragen):
    reflexion.antwort_felder[0].setPlainText("abc")
    reflexion.antwort_felder[0].setPlainText("abcd")
    zustand.setze_kw(KW46)
    assert fragen == [RUECKFRAGE]
