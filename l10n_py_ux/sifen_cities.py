"""Cities of the SIFEN catalog, copied from l10n_py_edi_sifende: the codes of l10n_py_base are not the ones of SIFEN."""

import csv
import re
import unicodedata
from functools import lru_cache

from odoo.tools import file_open

MAX_NAME = 30  # length of the name in the schema
ABBREVIATIONS = {
    "CNEL": "CORONEL",
    "GRAL": "GENERAL",
    "DR": "DOCTOR",
    "DRA": "DOCTORA",
    "PTE": "PRESIDENTE",
    "TTE": "TENIENTE",
    "CAP": "CAPITAN",
    "MCAL": "MARISCAL",
    "SGTO": "SARGENTO",
    "STA": "SANTA",
    "STO": "SANTO",
    "1RO": "PRIMERO",
    "1RA": "PRIMERA",
}


def _normalize(name):
    """Without accents, abbreviations nor the type of place: "(MUNICIPIO)"."""
    name = unicodedata.normalize("NFD", re.sub(r"\([^)]*\)?", " ", name or ""))
    name = "".join(char for char in name if not unicodedata.combining(char)).upper()
    words = re.sub(r"[^A-Z0-9]+", " ", name).split()
    return " ".join(ABBREVIATIONS.get(word, word) for word in words)


@lru_cache(maxsize=1)
def _load_cities():
    """Cities by department code and normalized name."""
    cities = {}
    with file_open("l10n_py_ux/data/sifen_cities.csv") as csv_file:
        for city in csv.DictReader(csv_file):
            if len(city["name"]) <= MAX_NAME:
                key = _normalize(city["name"])
                cities.setdefault(int(city["department_code"]), {}).setdefault(key, []).append(city)
    return cities


def find_city(department_code, name):
    """Return the city of the catalog, or None when it is unknown or its name is in several districts."""
    cities = _load_cities().get(int(department_code or 0), {})
    # Asuncion is the only city of the capital: its neighborhoods are cities in l10n_py_base
    matches = next(iter(cities.values())) if len(cities) == 1 else cities.get(_normalize(name), [])
    head = [city for city in matches if _normalize(city["district_name"]) == _normalize(name)]
    matches = head or matches
    return matches[0] if len({city["district_code"] for city in matches}) == 1 else None
