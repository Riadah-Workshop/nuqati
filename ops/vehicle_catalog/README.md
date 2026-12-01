# Vehicle catalogue: the make / model lists of the vehicle page

The vehicle page (add and edit, `web/src/VehicleEditPage.tsx`) asks for the **type first** (light or heavy), then the **make**, the **model** and the **year**, all as drop lists:

- *Light* (`LV`): cars, SUVs, pickups and vans up to 3.5 tonnes. *Heavy* (`HV`): trucks, tractor units, tippers, mixers, buses and coaches over 3.5 tonnes. A make can be in both (Toyota Hilux is light, Toyota Coaster is heavy).
- Every drop list ends with **Other (not in the list)**: the person types the name, so a missing make or model never blocks anybody. The year list is 1990 to 2040 with **Not available / other** (no year).
- The server still stores one text, `make_model` ("Toyota Hilux"), so nothing else in Nuqati (reports, the apps, search) changed. A vehicle stored with any other text is shown as typed text under *Other* and is never rewritten by opening it.

## Where the lists come from

| File | What it is |
|---|---|
| `light.txt`, `heavy.txt` | The hand-kept lists, one line per make (`Make: model, model`). Written for Saudi Arabia and the Gulf first and the world second. **Edit these.** |
| `third_party.json` | Names added from two open data sets (MIT licence, see `THIRD_PARTY_LICENSES.md`). Cleaned on the way in. Made by `extract_third_party.py`. |
| `build_catalog.py` | Merges the three into `web/src/vehicleCatalogData.ts` (the file the web app reads). The hand-kept spelling always wins. |

The result is about 150 light makes with 3,000 models and 97 heavy makes with 1,000 models (42 KB). It is **not** every vehicle ever made: no free data set covers all makes and models of the world, light and heavy, and the heavy and Chinese-market lists in particular are hand-written. Whatever is missing, *Other* covers it.

## Adding a make or a model

1. Add it to `light.txt` or `heavy.txt` (a new line for a new make; all the models of one make stay on one line).
2. `python3 ops/vehicle_catalog/build_catalog.py`
3. Commit `light.txt`/`heavy.txt` and `web/src/vehicleCatalogData.ts`. `backend/test_vehicle_catalog_contract.py` fails when the generated file is out of date, and `web/tests/vehicle_catalog.test.ts` checks the lists (clean names, no duplicates, each name fits the 120 characters the server stores, every make and model survives the trip to the stored text and back).

To refresh the open data (rarely needed), clone the two repositories named in `extract_third_party.py` and run it; then rebuild as above.

## Sources

- `global-car-models` (MIT, https://github.com/serhatkildaci/global-car-models): car makes and models of the world. Entries with brackets, slashes, Turkish "Serisi" labels and year names were dropped.
- `vehicle-make-model-data` (MIT, https://github.com/javadroider/vehicle-make-model-data, a fork of arthurkao/vehicle-make-model-data): US truck, tractor and bus makes and their models 2001-2016; only those makes are read, and the upper-case names are written the way people write them.
- Everything else was written by hand for this project.
