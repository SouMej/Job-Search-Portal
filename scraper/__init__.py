from .farojob import FarojobScraper
from .keejob import KeejobScraper
from .tanitjobs import TanitjobsScraper

SCRAPERS = {
    "tanitjobs": TanitjobsScraper,
    "keejob": KeejobScraper,
    "farojob": FarojobScraper,
}
