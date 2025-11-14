import httpx
from typing import Literal


SHORTENERS = {
    "bit.ly", "tinyurl.com", "goo.gl", "ow.ly", "t.co", "buff.ly",
    "is.gd", "tiny.cc", "cli.gs", "pic.gd", "DwarfURL.com", "yfrog.com",
    "migre.me", "ff.im", "tiny.pl", "url4.eu", "tr.im", "twit.ac",
    "su.pr", "twurl.nl", "snipurl.com", "short.to", "BudURL.com",
    "ping.fm", "post.ly", "Just.as", "bkite.com", "snipr.com",
    "fic.kr", "loopt.us", "doiop.com", "short.ie", "kl.am",
    "wp.me", "rubyurl.com", "om.ly", "to.ly", "bit.do",
    "lnkd.in", "db.tt", "qr.ae", "adf.ly", "bitly.com",
    "cur.lv", "tinyurl.com", "ity.im", "q.gs", "po.st",
    "bc.vc", "twitthis.com", "u.to", "j.mp", "buzurl.com",
    "cutt.us", "u.bb", "yourls.org", "x.co", "prettylinkpro.com",
    "scrnch.me", "filoops.info", "vzturl.com", "qr.net", "1url.com",
    "tweez.me", "v.gd", "tr.im", "link.zip.net"
}


def validate_url(url: str, timeout: int = 12) -> tuple[Literal["ok", "blocked", "broken", "needs_review"], str]:
    try:
        parsed_domain = httpx.URL(url).host
        if parsed_domain and parsed_domain in SHORTENERS:
            return ("broken", "URL shortener")

        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            response = client.head(url)
            if response.status_code >= 200 and response.status_code < 400:
                content_type = response.headers.get("content-type", "unknown")
                return ("ok", content_type)
            elif response.status_code >= 400 and response.status_code < 500:
                return ("broken", f"HTTP {response.status_code}")
            else:
                return ("needs_review", f"HTTP {response.status_code}")

    except httpx.TimeoutException:
        return ("broken", "Timeout")
    except httpx.RequestError as e:
        return ("broken", str(e))
    except Exception as e:
        return ("needs_review", str(e))
