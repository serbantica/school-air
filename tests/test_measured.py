"""The official readings: only valid hourly values of our stations, newest first, always labelled."""
from air import measured, publish


def value(parameter, v, name="Valori orare", valid=True, unit="µg/m³"):
    return {"parameter": parameter, "measurementValueName": name, "measurementUnit": unit, "usedValue": v, "valid": valid, "qaqcState": "Bruta"}


def at(hour, *values):
    return {"dateTime": f"2026-12-29T{hour:02d}:00:00Z", "measurementValuesData": list(values)}


def read(*times, code="B-3"):
    out = measured.parse([{"locationCode": code, "locationDataForTimestamps": list(times)}])
    return {s["id"]: {f["pollutant"]: f for f in s["figures"]} for s in out}


def test_newest_hour_wins_in_any_order():
    f = read(at(9, value("NO2", 70.04)), at(8, value("NO2", 10)))["B-3"]["no2"]
    assert (f["value"], f["time"], f["kind"], f["state"]) == (70.0, "2026-12-29T09:00:00+00:00", "measured", "raw")


def test_invalid_moving_average_and_other_units_are_ignored():
    got = read(at(8, value("NO2", 20)), at(9, value("NO2", 99, valid=False), value("NO2", None), value("NO2", 98, name="Media mobila orara"),
                                           value("NO2", 97, unit="ppb"), value("O3", 50)))["B-3"]
    assert got["no2"]["value"] == 20 and set(got) == {"no2"}


def test_other_stations_are_left_out_and_ours_never_borrow():
    got = read(at(9, value("PM 2.5", 30)), code="B-13")
    assert "B-13" not in got and got["B-3"] == {}


def test_every_reading_passes_the_label_gate():
    out = {"stations": measured.parse([{"locationCode": "B-1", "locationDataForTimestamps": [at(9, value("NO2", 1), value("PM 2.5", 2), value("PM 10", 3))]}])}
    assert publish.figure_problems(out) == (3, [])
