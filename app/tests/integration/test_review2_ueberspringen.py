"""Regressionstests zu A3 der zweiten Prüfung: Überspringen nur für geplante Serientermine."""

from dataclasses import replace
from datetime import date, time

import pytest

from balanceos.anwendung.fehler import RegelVerletzung
from balanceos.domaene.modell import Aktivitaet
from balanceos.domaene.typen import Aktivitaetsstatus, StandardSchluessel, Wochentag

TERMIN = date(2026, 11, 16)  # Montag vor HEUTE (18.11.2026)


def _serie_mit_termin(kontext, status: Aktivitaetsstatus):
    """Montagsserie ab 2.11.; der Termin am 16.11. erhält ``status``, Bewertung und Notiz."""
    bid = kontext.repos.bereiche.nach_schluessel(StandardSchluessel.BEWEGUNG).id
    vorlage = Aktivitaet(
        "Yoga",
        bid,
        date(2026, 11, 2),
        60,
        Aktivitaetsstatus.GEPLANT,
        beginn=time(18, 0),
        ende=time(19, 0),
    )
    serie = kontext.aktivitaeten.serie_anlegen(vorlage, frozenset({Wochentag.MO}), None)
    termin = next(
        t for t in kontext.repos.aktivitaeten.termine_der_serie(serie.id) if t.datum == TERMIN
    )
    zufriedenheit = 5 if status is Aktivitaetsstatus.DURCHGEFUEHRT else None
    termin = kontext.aktivitaeten.speichern(
        replace(termin, status=status, zufriedenheit=zufriedenheit, notiz="war super")
    )
    return serie, termin


@pytest.mark.parametrize("status", [Aktivitaetsstatus.DURCHGEFUEHRT, Aktivitaetsstatus.AUSGEFALLEN])
def test_ueberspringen_nicht_geplanter_termin_abgewiesen(kontext, status):
    serie, termin = _serie_mit_termin(kontext, status)
    with pytest.raises(RegelVerletzung) as info:
        kontext.aktivitaeten.termin_ueberspringen(termin.id)
    assert "geplant" in str(info.value)
    gelesen = kontext.aktivitaeten.aktivitaet(termin.id)
    assert gelesen is not None and gelesen.notiz == "war super"
    assert TERMIN not in kontext.aktivitaeten.serie(serie.id).ausnahmen


def test_ueberspringen_geplanter_termin_weiterhin_moeglich(kontext):
    serie, termin = _serie_mit_termin(kontext, Aktivitaetsstatus.GEPLANT)
    kontext.aktivitaeten.termin_ueberspringen(termin.id)
    assert kontext.aktivitaeten.aktivitaet(termin.id) is None
    assert TERMIN in kontext.aktivitaeten.serie(serie.id).ausnahmen
