"""Scraper Keejob — https://www.keejob.com

Liste   : /offres-emploi/?page=N   (15 offres par page, rendu côté serveur)
Offre   : /offres-emploi/{id}/{slug}/
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .base import BaseScraper
from .utils import (clean, extract_labeled_fields, find_jobposting,
                    jobposting_to_record, merge, meta_content, parse_french_date,
                    section_text)

OFFER_RE = re.compile(r"^https?://(www\.)?keejob\.com/offres-emploi/\d+/[^/]+/$")


class KeejobScraper(BaseScraper):
    name = "keejob"
    base_url = "https://www.keejob.com"

    def list_url(self, page: int) -> str:
        return f"{self.base_url}/offres-emploi/?page={page}"

    def is_offer_url(self, url: str) -> bool:
        # \d+ juste après /offres-emploi/ exclut les pages /offres-emploi/entreprises/...
        return bool(OFFER_RE.match(url))

    def parse_offer(self, url: str, soup: BeautifulSoup) -> dict:
        # 1) données structurées si présentes
        jp = find_jobposting(soup)
        from_jsonld = jobposting_to_record(jp) if jp else {}

        # 2) champs repérés par leur libellé
        from_labels = extract_labeled_fields(soup)

        # 3) éléments propres à la page
        h1 = soup.find("h1")
        page_text = soup.get_text(" ")
        statut = None
        m = re.search(r"Offre\s+(active|expirée|expiree|clôturée|cloturee)", page_text, re.I)
        if m:
            statut = clean(m[0])
        specific = {
            "titre": clean(h1.get_text(" ")) if h1 else meta_content(soup, "og:title"),
            "description": section_text(soup, ["description de l'offre", "description du poste",
                                               "description", "missions", "vos missions"])
                           or meta_content(soup, "og:description", "description"),
            "exigences": section_text(soup, ["profil recherche", "exigences", "competences requises"]),
            "statut": statut,
        }

        rec = merge(from_jsonld, from_labels, specific)
        # Les dates lues comme libellés sont du texte libre -> format ISO
        for col in ("date_publication", "date_expiration"):
            rec[col] = parse_french_date(rec.get(col)) or rec.get(col)
        return rec
