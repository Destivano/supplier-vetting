"""Extracteur de texte : HTML → texte nettoyé (trafilatura), sans menus ni pied de page."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import trafilatura


def texte_principal(html: str) -> str:
    """Texte principal de la page (sans menus, pieds de page, publicités)."""
    if not html:
        return ""
    texte = trafilatura.extract(html, include_comments=False, include_tables=True,
                                favor_recall=True) or ""
    return texte.strip()


def texte_complet(html: str) -> str:
    """Tout le texte visible, pied de page compris.

    Sert pour les mentions légales : le SIREN ou le KRS est souvent dans le pied de page,
    que trafilatura retire.
    """
    if not html:
        return ""
    principal = texte_principal(html)
    brut = trafilatura.html2txt(html) or ""
    brut = re.sub(r"[ \t]+", " ", brut)
    brut = re.sub(r"\n\s*\n+", "\n", brut).strip()
    if len(principal) >= 400 and principal in brut:
        return brut
    return (principal + "\n" + brut).strip() if principal not in brut else brut


def passages(texte: str, mots: list[str], max_caracteres: int, contexte: int = 300) -> str:
    """Garde les passages autour des mots utiles, pour rester sous la limite du LLM.

    Si le texte est déjà court, il est renvoyé tel quel.
    """
    if len(texte) <= max_caracteres:
        return texte
    bas = texte.lower()
    morceaux: list[tuple[int, int]] = []
    for mot in mots:
        for m in re.finditer(re.escape(mot.lower()), bas):
            morceaux.append((max(0, m.start() - contexte), min(len(texte), m.end() + contexte)))
    if not morceaux:
        return texte[:max_caracteres]
    morceaux.sort()
    fusion = [list(morceaux[0])]
    for d, f in morceaux[1:]:
        if d <= fusion[-1][1]:
            fusion[-1][1] = max(fusion[-1][1], f)
        else:
            fusion.append([d, f])
    resultat, total = [], 0
    for d, f in fusion:
        bout = texte[d:f]
        if total + len(bout) > max_caracteres:
            bout = bout[: max_caracteres - total]
        resultat.append(bout)
        total += len(bout)
        if total >= max_caracteres:
            break
    return "\n[…]\n".join(resultat)


MOTS_LIENS_LEGAUX = (
    "mentions-legales", "mentions legales", "mentions légales", "legal", "impressum", "imprint",
    "informations-legales", "cgv", "conditions-generales", "o-nas", "o nas", "kontakt",
    "yhteystiedot", "tietoa", "about", "a-propos", "qui-sommes-nous",
)
MOTS_LIENS_PRODUITS = (
    "produit", "product", "catalog", "gamme", "solutions", "qui-sommes", "about", "a-propos",
    "societe", "company", "entreprise", "notre-", "our-", "oferta", "tuotteet",
)


def liens(html: str, base: str) -> list[tuple[str, str]]:
    """Liens internes de la page : (url absolue, texte du lien)."""
    hote = urlparse(base).netloc.lower().removeprefix("www.")
    res, vus = [], set()
    for m in re.finditer(r'<a\s[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html or "",
                         flags=re.I | re.S):
        url = urljoin(base, m.group(1).strip())
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            continue
        if p.netloc.lower().removeprefix("www.") != hote:
            continue
        if re.search(r"\.(pdf|jpg|jpeg|png|gif|zip|docx?|xlsx?)$", p.path, re.I):
            continue
        texte = re.sub(r"<[^>]+>", " ", m.group(2))
        texte = " ".join(texte.split())[:80]
        cle = url.rstrip("/")
        if cle not in vus:
            vus.add(cle)
            res.append((url, texte))
    # Liens écrits dans le code de la page (menus construits en JavaScript).
    brut = (html or "").replace("\\/", "/")
    for m in re.finditer(r"https?://[^\s\"'<>\\)]+", brut):
        url = m.group(0).rstrip(".,;")
        p = urlparse(url)
        if p.netloc.lower().removeprefix("www.") != hote or "wp-json" in url or "?" in url:
            continue
        if re.search(r"\.(pdf|jpg|jpeg|png|gif|svg|webp|css|js|woff2?|ttf|zip|ico|xml)$", p.path, re.I):
            continue
        cle = url.rstrip("/")
        if cle not in vus:
            vus.add(cle)
            res.append((url, ""))
    return res


CHEMINS_LEGAUX_PAR_DEFAUT = ("mentions-legales/", "fr/mentions-legales/", "impressum", "legal-notice/")


def choisir_liens(tous: list[tuple[str, str]], mots: tuple[str, ...], maximum: int) -> list[str]:
    choisis = []
    for mot in mots:
        for url, texte in tous:
            cible = (url + " " + texte).lower()
            if mot in cible and url not in choisis:
                choisis.append(url)
                break
        if len(choisis) >= maximum:
            break
    return choisis


def domaine(url: str | None) -> str | None:
    if not url:
        return None
    if "://" not in url:
        url = "https://" + url
    hote = urlparse(url).netloc.lower().split(":")[0]
    return hote.removeprefix("www.") or None


def url_accueil(site: str) -> str:
    if "://" not in site:
        site = "https://" + site
    p = urlparse(site)
    return f"{p.scheme}://{p.netloc}/"
