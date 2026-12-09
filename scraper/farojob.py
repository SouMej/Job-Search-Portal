"""Scraper Farojob — https://www.farojob.net

Site WordPress (thème « noo-jobmonster »).
Liste   : /jobs/  puis  /jobs/page/N/   (pagination WordPress standard)
Offre   : /jobs/{slug}/
Taxonomies WordPress utilisées comme champs :
  /job-location/...  -> lieu        /job-type/...     -> type de contrat
  /job-category/...  -> secteur     /entreprises/...  -> entreprise

Attention : Farojob publie aussi des offres à l'étranger. On les garde ici
(données brutes) ; elles seront filtrées au sprint 3 (dimension « pertinence »).
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .base import BaseScraper
from .utils import (clean, extract_labeled_fields, find_jobposting,
                    jobposting_to_record, merge, meta_content, parse_french_date,
                    section_text)

OFFER_RE = re.compile(r"^https?://(www\.)?farojob\.net/jobs/(?!page/)[^/]+/$")
DESC_SELECTORS = ["[itemprop=description]", ".job-desc", ".job-description",
                  ".entry-content", "article .content", "article"]


def _links_text(soup: BeautifulSoup, fragment: str) -> str | None:
    """Texte de tous les liens dont l'URL contient `fragment` (ex. '/job-location/')."""
    values = []
    for a in soup.select(f'a[href*="{fragment}"]'):
        txt = clean(a.get_text(" "))
        if txt and txt not in values:
            values.append(txt)
    return ", ".join(values) or None


class FarojobScraper(BaseScraper):
    name = "farojob"
    base_url = "https://www.farojob.net"

    def list_url(self, page: int) -> str:
        return f"{self.base_url}/jobs/" if page == 1 else f"{self.base_url}/jobs/page/{page}/"

    def is_offer_url(self, url: str) -> bool:
        return bool(OFFER_RE.match(url))

    def parse_offer(self, url: str, soup: BeautifulSoup) -> dict:
        jp = find_jobposting(soup)
        from_jsonld = jobposting_to_record(jp) if jp else {}
        from_labels = extract_labeled_fields(soup)

        # On limite la recherche des taxonomies au contenu principal si possible,
        # pour ne pas lire les menus / la barre latérale.
        main = soup.find("main") or soup.find("article") or soup

        description = None
        for sel in DESC_SELECTORS:
            el = main.select_one(sel)
            if el:
                txt = clean(el.get_text(" "))
                if txt and len(txt) > 80:
                    description = txt
                    break

        date_pub = None
        time_tag = main.find("time")
        if time_tag:
            date_pub = parse_french_date(time_tag.get("datetime") or time_tag.get_text(" "))

        h1 = soup.find("h1")
        titre = clean(h1.get_text(" ")) if h1 else meta_content(soup, "og:title")
        if not titre or titre.lower() == "farojob":
            raise ValueError("page sans offre (titre = nom du site)")
        # L'entreprise est lue dans le TITRE ('X recrute Y') : les liens /entreprises/
        # de la page incluent la barre latérale (autres entreprises).
        m = re.match(r"^(.{2,70}?)\s+(?:recrute(?:nt)?|is hiring|is looking for|embauche)\s", titre, re.I)
        link_company = _links_text(main, "/entreprises/") or _links_text(main, "/companies/")
        if link_company:
            link_company = re.sub(r"^Entreprises,\s*", "", link_company).split(",")[0].strip()
        contrat = _links_text(main, "/job-type/")
        specific = {
            "titre": titre,
            "entreprise": clean(m[1]) if m else link_company,
            "lieu": _links_text(main, "/job-location/"),
            "type_contrat": contrat.split(",")[-1].strip() if contrat else None,  # sans le menu
            "mots_cles": _links_text(main, "/job-tag/"),
            "secteur": _links_text(main, "/job-category/"),
            "date_publication": date_pub,
            "description": description or section_text(soup, ["description", "missions"])
                           or meta_content(soup, "og:description", "description"),
            "exigences": section_text(soup, ["profil recherche", "profil", "exigences",
                                             "qualifications requises"]),
        }

        rec = merge(from_jsonld, specific, from_labels)
        if (rec.get("mots_cles") or "").lower().startswith("fréquence des e-mails"):
            rec["mots_cles"] = None                                  # widget newsletter, pas des mots-clés
        for col in ("date_publication", "date_expiration"):
            rec[col] = parse_french_date(rec.get(col)) or rec.get(col)
        return rec
