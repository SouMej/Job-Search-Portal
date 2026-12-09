"""
Classe de base commune aux trois scrapers.

Elle gère tout ce qui ne dépend pas du site :
  - le téléchargement poli (pause aléatoire, respect de robots.txt, réessais),
  - le mode navigateur optionnel (Playwright) si un site bloque `requests`,
  - la sauvegarde du HTML brut en mode debug,
  - la boucle "pages de liste -> pages d'offres -> lignes du CSV".

Chaque site n'a plus qu'à définir deux méthodes :
  - offer_urls(page)  : les URLs d'offres visibles sur la page de liste n°page
  - parse_offer(url, soup) : un dict avec les colonnes de COLUMNS
"""
from __future__ import annotations

import hashlib
import logging
import random
import re
import time
from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path
from typing import Iterator
from urllib import robotparser
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

# Schéma de sortie : identique au CSV de départ (jobs_tunisie.csv)
COLUMNS = [
    "source", "url", "reference", "titre", "entreprise", "lieu", "secteur",
    "metiers", "type_contrat", "mode_travail", "experience", "niveau_etudes",
    "langues", "salaire", "date_publication", "date_expiration", "statut",
    "description", "exigences", "nombre_postes", "mots_cles", "date_scraping",
]

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def strip_query(url: str) -> str:
    """Enlève ?source=... et #ancre, et encode les accents ('é' -> '%C3%A9'),
    pour qu'une même offre ait toujours exactement la même URL."""
    p = urlsplit(url)
    path = quote(unquote(p.path), safe="/")
    return urlunsplit(("https", p.netloc.lower(), path, "", ""))


class BaseScraper(ABC):
    name: str = "base"          # valeur de la colonne 'source'
    base_url: str = ""          # ex. 'https://www.keejob.com'

    def __init__(self, delay: tuple[float, float] = (1.0, 2.5),
                 debug_dir: Path | None = None, use_browser: bool = False):
        self.log = logging.getLogger(self.name)
        self.delay = delay
        self.debug_dir = debug_dir
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.robots = self._load_robots()
        self._pw = self._browser = None
        if use_browser:
            self._start_browser()

    # ------------------------------------------------------------------ robots
    def _load_robots(self):
        """Lit robots.txt : les URLs interdites par le site ne seront pas visitées."""
        rp = robotparser.RobotFileParser()
        try:
            r = self.session.get(self.base_url + "/robots.txt", timeout=15)
            if r.status_code != 200:
                return None  # pas de robots.txt -> tout est autorisé
            rp.parse(r.text.splitlines())
            return rp
        except requests.RequestException:
            self.log.warning("robots.txt inaccessible, on continue prudemment")
            return None

    def allowed(self, url: str) -> bool:
        return self.robots is None or self.robots.can_fetch(USER_AGENT, url)

    # ---------------------------------------------------------------- browser
    def _start_browser(self):
        """Mode --browser : Playwright ouvre un vrai Chromium (pages en JavaScript
        ou sites qui renvoient 403 à requests)."""
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=True)
        self._page = self._browser.new_page(user_agent=USER_AGENT, locale="fr-FR")

    def close(self):
        if self._browser:
            self._browser.close()
            self._pw.stop()

    # ------------------------------------------------------------------ fetch
    def get_soup(self, url: str) -> BeautifulSoup | None:
        """Télécharge une page et renvoie un objet BeautifulSoup (ou None)."""
        if not self.allowed(url):
            self.log.warning("Interdit par robots.txt : %s", url)
            return None
        for attempt in range(1, 4):                     # 3 essais maximum
            time.sleep(random.uniform(*self.delay))     # politesse envers le serveur
            try:
                if self._browser:
                    self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    html = self._page.content()
                else:
                    r = self.session.get(url, timeout=20)
                    if r.status_code == 404:
                        return None
                    if r.status_code in (403, 429, 503):
                        wait = 10 * attempt
                        self.log.warning("HTTP %s sur %s, pause %ss (essai %s/3)",
                                         r.status_code, url, wait, attempt)
                        time.sleep(wait)
                        continue
                    r.raise_for_status()
                    r.encoding = r.apparent_encoding or r.encoding
                    html = r.text
                self._save_debug(url, html)
                return BeautifulSoup(html, "lxml")
            except Exception as exc:  # réseau, timeout, Playwright...
                self.log.warning("Erreur %s sur %s (essai %s/3)", exc, url, attempt)
        self.log.error("Abandon : %s", url)
        return None

    def _save_debug(self, url: str, html: str):
        """En mode --debug, garde une copie du HTML pour analyser un échec."""
        if self.debug_dir:
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            name = re.sub(r"[^a-zA-Z0-9]+", "_", urlsplit(url).path)[:80] or "index"
            (self.debug_dir / f"{self.name}_{name}.html").write_text(html, encoding="utf-8")

    # ---------------------------------------------------------- à implémenter
    @abstractmethod
    def list_url(self, page: int) -> str:
        """URL de la page de liste n°page (page commence à 1)."""

    @abstractmethod
    def is_offer_url(self, url: str) -> bool:
        """True si le lien pointe vers une page d'offre de ce site."""

    @abstractmethod
    def parse_offer(self, url: str, soup: BeautifulSoup) -> dict:
        """Extrait les colonnes d'une page d'offre."""

    # ---------------------------------------------------------------- commun
    def offer_urls(self, page: int) -> list[str]:
        """Récupère les liens d'offres d'une page de liste, sans doublons."""
        soup = self.get_soup(self.list_url(page))
        if soup is None:
            return []
        urls: list[str] = []
        for a in soup.find_all("a", href=True):
            url = strip_query(urljoin(self.base_url + "/", a["href"]))
            if self.is_offer_url(url) and url not in urls:
                urls.append(url)
        return urls

    @staticmethod
    def reference_from(url: str, soup: BeautifulSoup | None = None) -> int:
        """Identifiant numérique de l'offre : le nombre dans l'URL, sinon
        l'identifiant WordPress, sinon un hash stable de l'URL."""
        m = re.search(r"/(\d{4,})/", url)
        if m:
            return int(m[1])
        if soup is not None:
            body = soup.find("body", class_=re.compile(r"postid-\d+"))
            if body:
                m = re.search(r"postid-(\d+)", " ".join(body["class"]))
                if m:
                    return int(m[1])
        return int(hashlib.md5(url.encode()).hexdigest()[:12], 16)

    def run(self, max_pages: int = 5, max_offers: int | None = None,
            known_urls: set[str] | None = None) -> Iterator[dict]:
        """Boucle principale : parcourt les pages de liste puis chaque offre.

        known_urls : URLs déjà collectées -> ignorées (mode incrémental, utile
        pour la mise à jour automatique du portail).
        """
        known_urls = known_urls or set()
        count, today = 0, date.today().isoformat()
        for page in range(1, max_pages + 1):
            urls = self.offer_urls(page)
            self.log.info("Page %s : %s offres trouvées", page, len(urls))
            if not urls:
                break  # plus de résultats -> fin de la pagination
            new = [u for u in urls if u not in known_urls]
            if known_urls and not new:
                self.log.info("Aucune nouvelle offre sur cette page, arrêt.")
                break
            for url in new:
                soup = self.get_soup(url)
                if soup is None:
                    continue
                try:
                    rec = self.parse_offer(url, soup)
                except Exception as exc:  # une offre mal formée ne doit pas tout arrêter
                    self.log.warning("Parsing raté %s : %s", url, exc)
                    continue
                rec.update(source=self.name, url=url, date_scraping=today)
                rec.setdefault("reference", self.reference_from(url, soup))
                known_urls.add(url)
                yield {c: rec.get(c) for c in COLUMNS}
                count += 1
                if max_offers and count >= max_offers:
                    return
