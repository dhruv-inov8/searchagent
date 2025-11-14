import hashlib
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode


def normalize_url(url: str) -> str:
    parsed = urlparse(url)

    scheme = parsed.scheme.lower() if parsed.scheme else "https"
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") if parsed.path != "/" else parsed.path

    query_params = parse_qs(parsed.query)
    filtered_params = {
        k: v for k, v in query_params.items()
        if not k.startswith(("utm_", "fbclid", "gclid", "ref", "_ga", "mc_"))
    }
    clean_query = urlencode(filtered_params, doseq=True) if filtered_params else ""

    normalized = urlunparse((scheme, netloc, path, "", clean_query, ""))
    return normalized


def compute_fingerprint(url: str) -> str:
    normalized = normalize_url(url)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
