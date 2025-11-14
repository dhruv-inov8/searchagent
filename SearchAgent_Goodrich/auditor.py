import tldextract
from models import CuratedResource


PREFERRED_DOMAINS = {
    "gov": 95,
    "edu": 90,
    "ac.uk": 92,
    "ox.ac.uk": 95,
    "cam.ac.uk": 95,
    "stanford.edu": 92,
    "mit.edu": 92,
    "harvard.edu": 92,
    "yale.edu": 92,
    "princeton.edu": 92,
    "uchicago.edu": 92,
    "columbia.edu": 92,
    "berkeley.edu": 92,
}

KNOWN_AUTHORITATIVE = {
    "loc.gov": 95,
    "bl.uk": 95,
    "bnf.fr": 95,
    "gutenberg.org": 90,
    "archive.org": 88,
    "perseus.tufts.edu": 92,
    "plato.stanford.edu": 95,
    "oxfordreference.com": 90,
    "britannica.com": 88,
    "metmuseum.org": 92,
    "si.edu": 92,
    "jstor.org": 90,
    "arxiv.org": 90,
    "doaj.org": 88,
    "pubmed.ncbi.nlm.nih.gov": 90,
    "worldcat.org": 85,
    "hathitrust.org": 88,
    "europeana.eu": 88,
    "gallica.bnf.fr": 90,
}


def compute_trust_score(url: str, domain: str) -> int:
    if domain in KNOWN_AUTHORITATIVE:
        return KNOWN_AUTHORITATIVE[domain]

    extracted = tldextract.extract(url)
    suffix = extracted.suffix

    if suffix == "gov":
        return PREFERRED_DOMAINS.get("gov", 95)
    elif suffix == "edu" or ".edu" in domain:
        return PREFERRED_DOMAINS.get("edu", 90)
    elif "ac.uk" in domain:
        return PREFERRED_DOMAINS.get("ac.uk", 92)
    elif any(preferred in domain for preferred in PREFERRED_DOMAINS):
        for pref, score in PREFERRED_DOMAINS.items():
            if pref in domain:
                return score

    if "library" in domain or "museum" in domain or "archive" in domain:
        return 85

    return 70


def audit_resources(resources: list[CuratedResource], min_trust: int) -> list[CuratedResource]:
    kept = []

    for resource in resources:
        trust_score = compute_trust_score(str(resource.url), resource.domain)
        resource.trust_score = trust_score

        if trust_score >= min_trust:
            kept.append(resource)
        else:
            print(f"Filtered out (trust {trust_score}): {resource.url}")

    return kept
