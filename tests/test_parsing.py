"""Tests hors-ligne du parsing (sans réseau) : python -m pytest tests -q"""
from datetime import date

from bs4 import BeautifulSoup

from scraper import FarojobScraper, KeejobScraper, TanitjobsScraper
from scraper.base import BaseScraper, strip_query
from scraper.utils import extract_labeled_fields, parse_french_date

# Pas d'accès réseau pendant les tests : robots.txt ignoré
BaseScraper._load_robots = lambda self: None


def soup(html):
    return BeautifulSoup(html, "lxml")


def test_dates():
    today = date(2026, 12, 9)
    assert parse_french_date("8 décembre 2026") == "2026-12-08"
    assert parse_french_date("08/12/2026") == "2026-12-08"
    assert parse_french_date("2026-12-08T10:00:00+01:00") == "2026-12-08"
    assert parse_french_date("il y a 3 jours", today) == "2026-12-06"
    assert parse_french_date("Hier", today) == "2026-12-08"
    assert parse_french_date("Confidentiel") is None


def test_labels_longest_match():
    s = soup("""<ul><li><strong>Lieu de travail :</strong> Télétravail</li>
               <li><strong>Lieu :</strong> Tunis</li>
               <li><span>Date d'expiration</span><span>31/12/2026</span></li>
               <li><dt>Salaire</dt><dd>1200 - 1500 TND</dd></li>
               <li>Expérience 2 à 5 ans</li></ul>""")
    f = extract_labeled_fields(s)
    assert f["mode_travail"] == "Télétravail"
    assert f["lieu"] == "Tunis"
    assert f["date_expiration"] == "31/12/2026"
    assert "date_publication" not in f
    assert f["salaire"] == "1200 - 1500 TND"
    assert f["experience"] == "2 à 5 ans"


def test_jsonld_keejob():
    html = """<html><head><script type="application/ld+json">
    {"@context":"https://schema.org","@type":"JobPosting","title":"Développeur React",
     "hiringOrganization":{"@type":"Organization","name":"ACME"},
     "datePosted":"2026-12-01","validThrough":"2026-12-31",
     "employmentType":["CDI"],"description":"<ul><li>Coder</li><li>Tester</li></ul>",
     "jobLocation":{"address":{"addressLocality":"Tunis","addressCountry":"TN"}},
     "baseSalary":{"currency":"TND","value":{"minValue":2000,"maxValue":3000}}}
    </script></head><body><h1>Développeur React</h1><p>Offre active</p></body></html>"""
    url = "https://www.keejob.com/offres-emploi/250025/developpeur-react/"
    rec = KeejobScraper().parse_offer(url, soup(html))
    assert rec["titre"] == "Développeur React"
    assert rec["entreprise"] == "ACME"
    assert rec["salaire"] == "2000 - 3000 TND"
    assert rec["lieu"] == "Tunis, TN"
    assert rec["description"] == "* Coder * Tester"
    assert rec["statut"] == "Offre active"


def test_url_filters():
    k, t, f = KeejobScraper(), TanitjobsScraper(), FarojobScraper()
    assert k.is_offer_url("https://www.keejob.com/offres-emploi/250025/technicien-maintenance/")
    assert not k.is_offer_url("https://www.keejob.com/offres-emploi/entreprises/12/acme/")
    assert t.is_offer_url("https://www.tanitjobs.com/job/2083450/technicien-de-production/")
    assert f.is_offer_url("https://www.farojob.net/jobs/stgi-marine-recrute-dessinateur-be/")
    assert not f.is_offer_url("https://www.farojob.net/jobs/page/2/")
    assert strip_query("https://x.com/a/?source=search#top") == "https://x.com/a/"
    assert strip_query("https://x.com/job/1/agent-de-méthode/") == \
        strip_query("https://x.com/job/1/agent-de-m%C3%A9thode/")


def test_farojob_taxonomies():
    html = """<html><body class="single postid-98765"><main><article>
      <h1>STGI Marine recrute Dessinateur BE</h1>
      <a href="https://www.farojob.net/entreprises/stgi-marine/">STGI Marine</a>
      <a href="https://www.farojob.net/job-location/sfax/">Sfax, Tunisie</a>
      <a href="https://www.farojob.net/job-type/cdi/">CDI</a>
      <a href="https://www.farojob.net/job-category/industrie/">Industrie</a>
      <time datetime="2026-11-13">13 novembre 2026</time>
      <div class="job-desc"><p>Nous recherchons un dessinateur bureau d'études
      maîtrisant SolidWorks et AutoCAD, 2 ans d'expérience minimum.</p></div>
    </article></main></body></html>"""
    url = "https://www.farojob.net/jobs/stgi-marine-recrute-dessinateur-be/"
    s = soup(html)
    rec = FarojobScraper().parse_offer(url, s)
    assert rec["entreprise"] == "STGI Marine"
    assert rec["lieu"] == "Sfax, Tunisie"
    assert rec["type_contrat"] == "CDI"
    assert rec["secteur"] == "Industrie"
    assert rec["date_publication"] == "2026-11-13"
    assert "SolidWorks" in rec["description"]
    assert BaseScraper.reference_from(url, s) == 98765


def test_farojob_corrections():
    import pytest
    from src.text import clean_title, entreprise_from_title
    from src.preparation import parse_lieu
    assert clean_title("Hôtel le Pacha recrute Commis de Restaurant") == "Commis de Restaurant"
    assert clean_title("Happyness recrute des Conseiller.es de Vente") == "Conseiller de Vente"
    assert clean_title("Chargé de recherche clinique (H/F)") == "Chargé de recherche clinique"
    assert entreprise_from_title("Outsourcia is looking for Customer Support") == "Outsourcia"
    assert parse_lieu("Avenue 2 Mars, Ksar Hellal, Tunisia") == ("Monastir", "Tunisie")
    assert parse_lieu("Nouakchott") == (None, "Étranger")
    html = """<html><body><main><article><h1>Farojob</h1></article></main></body></html>"""
    with pytest.raises(ValueError):
        FarojobScraper().parse_offer("https://www.farojob.net/jobs/x/", soup(html))
    html = """<html><body><main><article><h1>ACME recrute Comptable</h1>
      <a href="https://www.farojob.net/entreprises/autre/">Entreprises, Autre Société</a>
      <a href="https://www.farojob.net/job-type/a/">Emploi Concours</a>
      <a href="https://www.farojob.net/job-type/b/">Secteur privé</a>
      <div class="job-desc"><p>Tenue de la comptabilité générale et analytique, déclarations fiscales.</p></div>
    </article></main></body></html>"""
    rec = FarojobScraper().parse_offer("https://www.farojob.net/jobs/acme-recrute-comptable/", soup(html))
    assert rec["entreprise"] == "ACME"
    assert rec["type_contrat"] == "Secteur privé"
