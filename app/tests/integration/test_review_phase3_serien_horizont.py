"""Regressionstests der zweiten Abschlussprüfung: Serientermine und 52-Wochen-Horizont.

GR17 begrenzt die erzeugten Termine auf 52 Wochen, GR18 legt beim Verschieben
nur für das ursprüngliche Datum eine Ausnahme an, GR19 ändert zukünftige,
unbearbeitete Termine einer Serie.
"""

from dataclasses import replace
from datetime import date

import pytest

from balanceos.domaene.modell import Aktivitaet
from balanceos.domaene.typen import Aktivitaetsstatus, StandardSchluessel, Wochentag


@pytest.fixture
def uhr():
    """Veränderbares „heute“, damit Tests den Lauf der Zeit nachstellen können."""
    return {"heute": date(2026, 11, 22)}  # Sonntag, KW 47/2026


@pytest.fixture
def kontext(uhr):
    from balanceos.anwendung.kontext import AppKontext

    k = AppKontext.erstellen(":memory:", heute=lambda: uhr["heute"])
    yield k
    k.db.schliessen()


def _vorlage(kontext, tag: date, **felder) -> Aktivitaet:
    bid = kontext.repos.bereiche.nach_schluessel(StandardSchluessel.BEWEGUNG).id
    return Aktivitaet(
        titel="Yoga",
        lebensbereich_id=bid,
        datum=tag,
        dauer_minuten=60,
        status=Aktivitaetsstatus.GEPLANT,
        **felder,
    )


def _termine_am(kontext, serie, tag: date) -> list[Aktivitaet]:
    return [t for t in kontext.repos.aktivitaeten.termine_der_serie(serie.id) if t.datum == tag]


def test_serie_aendern_behaelt_regulaeren_termin_am_zieldatum_einer_verschiebung(kontext):
    """Verschiebung auf einen anderen Serientag: Der reguläre Termin dort bleibt (GR18, GR19)."""
    serie = kontext.aktivitaeten.serie_anlegen(
        _vorlage(kontext, date(2026, 11, 23)), frozenset({Wochentag.MO}), None
    )
    termin = _termine_am(kontext, serie, date(2026, 11, 30))[0]
    kontext.aktivitaeten.speichern(replace(termin, datum=date(2026, 12, 7), titel="verschoben"))

    geladen = kontext.aktivitaeten.serie(serie.id)
    geladen.titel = "Yoga am Abend"
    kontext.aktivitaeten.serie_aendern(geladen)

    am_ziel = sorted(t.titel for t in _termine_am(kontext, serie, date(2026, 12, 7)))
    assert am_ziel == ["Yoga am Abend", "verschoben"]
    assert _termine_am(kontext, serie, date(2026, 11, 30)) == []
    assert [t.titel for t in _termine_am(kontext, serie, date(2026, 12, 14))] == ["Yoga am Abend"]


def test_horizont_fortschreiben_erzeugt_regulaeren_termin_trotz_verschobenem_termin(kontext, uhr):
    """Ein über den Horizont hinaus verschobener Termin verdrängt keinen späteren Serientermin."""
    serie = kontext.aktivitaeten.serie_anlegen(
        _vorlage(kontext, date(2026, 11, 23)), frozenset({Wochentag.MO}), None
    )
    bis = kontext.aktivitaeten.serie(serie.id).generiert_bis
    ziel = date(2027, 11, 29)  # Montag nach dem Horizont
    assert ziel > bis
    termin = _termine_am(kontext, serie, date(2026, 11, 30))[0]
    kontext.aktivitaeten.speichern(replace(termin, datum=ziel, titel="verschoben"))

    uhr["heute"] = date(2026, 12, 13)
    kontext.aktivitaeten.horizont_fortschreiben()

    assert sorted(t.titel for t in _termine_am(kontext, serie, ziel)) == ["Yoga", "verschoben"]


def test_serie_anlegen_jenseits_des_horizonts_speichert_die_vorlage(kontext, uhr):
    """Start hinter dem Horizont: Die Vorlage wird zum ersten Termin und geht nicht verloren."""
    start = date(2027, 12, 6)  # Montag, nach dem Horizont 21.11.2027
    serie = kontext.aktivitaeten.serie_anlegen(
        _vorlage(kontext, start, notiz="Kurs beginnt"), frozenset({Wochentag.MO}), None
    )

    erste = _termine_am(kontext, serie, start)
    assert [t.notiz for t in erste] == ["Kurs beginnt"]

    uhr["heute"] = date(2026, 12, 8)  # Horizont 07.12.2027: Startdatum jetzt innerhalb
    kontext.aktivitaeten.horizont_fortschreiben()
    assert [t.notiz for t in _termine_am(kontext, serie, start)] == ["Kurs beginnt"]
    assert len(_termine_am(kontext, serie, date(2027, 12, 13))) == 0
    uhr["heute"] = date(2026, 12, 14)  # Horizont 13.12.2027
    kontext.aktivitaeten.horizont_fortschreiben()
    assert len(_termine_am(kontext, serie, date(2027, 12, 13))) == 1


def test_bearbeitete_vorlage_jenseits_des_horizonts_wird_nicht_verdoppelt(kontext, uhr):
    """Auch eine später bearbeitete Vorlage hinter dem Horizont bleibt der einzige Termin."""
    start = date(2027, 12, 6)
    serie = kontext.aktivitaeten.serie_anlegen(
        _vorlage(kontext, start), frozenset({Wochentag.MO}), None
    )
    vorlage = _termine_am(kontext, serie, start)[0]
    kontext.aktivitaeten.speichern(replace(vorlage, notiz="geändert"))

    uhr["heute"] = date(2026, 12, 14)
    kontext.aktivitaeten.horizont_fortschreiben()
    assert [t.notiz for t in _termine_am(kontext, serie, start)] == ["geändert"]
