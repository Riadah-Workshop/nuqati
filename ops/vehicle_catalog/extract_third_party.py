"""Reads two open data sets (cloned next to this repository) and writes third_party.json: the make / model names that
build_catalog.py adds to the hand-kept lists. Run it only when you want fresher data; the result is committed, so nobody needs the clones
to build the catalogue.

    git clone --depth 1 https://github.com/serhatkildaci/global-car-models /tmp/global-car-models
    git clone --depth 1 https://github.com/javadroider/vehicle-make-model-data /tmp/vehicle-make-model-data
    python3 ops/vehicle_catalog/extract_third_party.py /tmp/global-car-models /tmp/vehicle-make-model-data

Both are MIT licensed (see README.md). Only what the vehicle page needs is kept, and the data is cleaned on the way in:
  * cars (global-car-models): names with brackets or slashes, Turkish "Serisi" labels and "HP" year names are dropped;
  * trucks and buses (vehicle-make-model-data, US 2001-2016): only truck, tractor, bus and coach makes are kept, motorcycles, boats and
    snow machines are not, and the upper-case names are written the way people write them.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

REJECT_CAR = re.compile(r"[()/]|Serisi| HP$|Series Coup")

# javadroider make -> the name used in the catalogue. Only these makes are read for the heavy list.
HEAVY_MAKES = {
    "FREIGHTLINER": "Freightliner", "KENWORTH": "Kenworth", "PETERBILT": "Peterbilt", "MACK": "Mack", "INTERNATIONAL": "International",
    "WESTERN STAR": "Western Star", "STERLING": "Sterling", "STERLING TRUCK": "Sterling", "BLUE BIRD": "Blue Bird", "GILLIG": "Gillig",
    "MOTOR COACH INDUSTRIES": "Motor Coach Industries", "NEW FLYER": "New Flyer", "NOVA BUS CORPORATION": "Nova Bus", "ORION BUS": "Orion",
    "IC CORPORATION": "IC Bus", "CRANE CARRIER": "Crane Carrier", "AUTOCAR LLC.": "Autocar", "OSHKOSH MOTOR TRUCK CO.": "Oshkosh",
    "HINO": "Hino", "UD": "UD Trucks", "MITSUBISHI FUSO": "Mitsubishi Fuso", "WORKHORSE": "Workhorse", "PIERCE MFG. INC.": "Pierce",
}
# Isuzu also made cars and SUVs in that data set: only its trucks and buses are heavy.
ISUZU_HEAVY = {"FRR", "FSR", "FTR", "FVR", "FXR", "HTR", "HVR", "NPR", "NPR-HD", "NQR", "NRR", "REACH"}
SHORT_WORDS = {"ALL", "BUS", "LOW", "THE", "AND", "FOR", "ONE", "MID"}  # three letters or fewer, but words, not codes


def pretty(name: str) -> str:
    """'CS300P MID-LINER' -> 'CS300P Mid-Liner'; codes with digits or up to three letters stay upper case."""
    def word(token: str) -> str:
        if not token.isupper():
            return token
        if any(c.isdigit() for c in token) or (len(token) <= 3 and token not in SHORT_WORDS):
            return token
        return token.capitalize()
    return " ".join("-".join(word(part) for part in token.split("-")) for token in name.split())


def main(global_cars: Path, us_data: Path) -> None:
    cars = json.loads((global_cars / "data" / "models.json").read_text(encoding="utf-8"))
    light = {}
    for make, models in cars.items():
        kept = sorted({m.strip() for m in models if m.strip() and not REJECT_CAR.search(m)}, key=str.lower)
        if kept:
            light[make.strip()] = kept

    rows = json.loads((us_data / "json_data.json").read_text(encoding="utf-8"))
    heavy = {}
    for row in rows:
        make = HEAVY_MAKES.get(row["make"]) or ("Isuzu" if row["make"] == "ISUZU" else None)
        if not make:
            continue
        if row["make"] == "ISUZU" and row["model"] not in ISUZU_HEAVY:
            continue
        heavy.setdefault(make, set()).add(pretty(row["model"].strip()))
    heavy = {make: sorted(models, key=str.lower) for make, models in sorted(heavy.items())}

    payload = {
        "sources": [
            {"name": "global-car-models", "url": "https://github.com/serhatkildaci/global-car-models", "license": "MIT",
             "copyright": "Copyright (c) 2025 Global Car Models", "used_for": "light"},
            {"name": "vehicle-make-model-data", "url": "https://github.com/javadroider/vehicle-make-model-data", "license": "MIT",
             "copyright": "Copyright (c) 2015 Arthur C. Kao", "used_for": "heavy"},
        ],
        "light": light,
        "heavy": heavy,
    }
    (HERE / "third_party.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    print(f"third_party.json: {len(light)} light makes / {sum(map(len, light.values()))} models, "
          f"{len(heavy)} heavy makes / {sum(map(len, heavy.values()))} models")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
