"""Scraper Tanitjobs — https://www.tanitjobs.com

Liste   : /jobs/?page=N   (rendu côté serveur)
Offre   : /job/{id}/{slug}/
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .base import BaseScraper
from .utils import (clean, extract_labeled_fields, find_jobposting,
                    jobposting_to_record, merge, meta_content, parse_french_date,
                    section_text)

OFFER_RE = re.compile(r"^https?://(www\.)?tanitjobs\.com/job/\d+/[^/]*/?$")


class TanitjobsScraper(BaseScraper):
    name = "tanitjobs"
    base_url = "https://www.tanitjobs.com"

    def list_url(self, page: int) -> str:
        return f"{self.base_url}/jobs/?page={page}"

    def is_offer_url(self, url: str) -> bool:
        return bool(OFFER_RE.match(url))

    def parse_offer(self, url: str, soup: BeautifulSoup) -> dict:
        jp = find_jobposting(soup)
        from_jsonld = jobposting_to_record(jp) if jp else {}
        from_labels = extract_labeled_fields(soup)

        h1 = soup.find("h1")
        specific = {
            "titre": clean(h1.get_text(" ")) if h1 else meta_content(soup, "og:title"),
            "description": section_text(soup, ["description de l'emploi", "description du poste",
                                               "description de l'offre", "description"])
                           or meta_content(soup, "og:description", "description"),
            "exigences": section_text(soup, ["exigences de l'emploi", "exigences",
                                             "profil recherche", "qualifications"]),
        }

        rec = merge(from_jsonld, from_labels, specific)
        for col in ("date_publication", "date_expiration"):
            rec[col] = parse_french_date(rec.get(col)) or rec.get(col)
        # nombre_postes : on ne garde que le nombre ('3 postes' -> 3)
        if rec.get("nombre_postes"):
            m = re.search(r"\d+", str(rec["nombre_postes"]))
            rec["nombre_postes"] = int(m[0]) if m else None
        return rec
