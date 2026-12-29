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

# Cities of l10n_py_base with another name in the catalog: department and name to code
ALIASES = {
    (2, "SAN ALFREDO"): "6521",
    (2, "SAN CARLOS DEL APA"): "6503",
    (3, "GENERAL ELIZARDO AQUINO"): "177",
    (3, "GENERAL FRANCISCO ISIDORO RESQUIN"): "1684",
    (3, "GUAJAYVI"): "5712",
    (3, "SAN PEDRO DEL YCUAMANDYYU"): "1157",
    (4, "MBOCAYATY DEL YHAGUY"): "5891",
    (5, "CAPITAN MAURICIO JOSE TROCHE"): "2810",
    (5, "DOCTOR BOTTRELL"): "2881",
    (5, "PASO YOBAI"): "4595",
    (5, "TEBICUARY"): "6420",
    (6, "DOCTOR CECILIO BAEZ"): "3181",
    (6, "DOCTOR J EULOGIO ESTIGARRIBIA"): "752",
    (6, "DOCTOR JUAN MANUEL FRUTOS"): "675",
    (6, "JOSE DOMINGO OCAMPOS"): "757",
    (6, "MARISCAL FRANCISCO SOLANO LOPEZ"): "792",
    (6, "NUEVA LONDRES"): "3222",
    (6, "RAUL ARSENIO OVIEDO"): "778",
    (6, "SAN JOSE DE LOS ARROYOS"): "561",
    (7, "DOCTOR MOISES S BERTONI"): "4411",
    (7, "GENERAL HIGINIO MORINIGO"): "4376",
    (8, "CARLOS ANTONIO LOPEZ"): "1456",
    (8, "EDELIRA"): "6400",
    (8, "GENERAL ARTIGAS"): "1861",
    (8, "MAYOR JULIO DIONISIO OTANO"): "1471",
    (8, "NUEVA ALBORADA"): "1406",
    (9, "SAN JUAN BAUTISTA DE LAS MISIONES"): "1524",
    (10, "ROQUE GONZALEZ DE SANTA CRUZ"): "5244",
    (11, "DOCTOR JUAN LEON MALLORQUIN"): "3435",
    (11, "DOCTOR RAUL PENA"): "6620",
    (11, "IRUNA"): "5699",
    (11, "ITAKYRY"): "3461",
    (13, "MAYOR JOSE DEJESUS MARTINEZ"): "4137",
    (13, "SAN JUAN BAUTISTA DE NEEMBUCU"): "4149",
    (15, "GENERAL JOSE MARIA BRUGUEZ"): "3666",
    (15, "PUERTO PINASCO"): "3864",
    (16, "MARISCAL JOSE FELIX ESTIGARRIBIA"): "5506",
    (18, "LA PALOMA DEL ESPIRITU SANTO"): "4602",
    (18, "VILLA CURUGUATY"): "4881",
    (18, "YASY CANY"): "4607",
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
    department_code = int(department_code or 0)
    cities = _load_cities().get(department_code, {})
    alias = ALIASES.get((department_code, _normalize(name)))
    if alias:
        return next(city for same_name in cities.values() for city in same_name if city["code"] == alias)
    # Asuncion is the only city of the capital: its neighborhoods are cities in l10n_py_base
    matches = next(iter(cities.values())) if len(cities) == 1 else cities.get(_normalize(name), [])
    head = [city for city in matches if _normalize(city["district_name"]) == _normalize(name)]
    matches = head or matches
    return matches[0] if len({city["district_code"] for city in matches}) == 1 else None
