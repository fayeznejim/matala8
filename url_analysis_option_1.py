from urllib.parse import urlparse, parse_qsl
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


def split_host(hostname: str):
    """
    Returns (subdomain, domain, tld).
    If tldextract is installed, use it (better for multi-part TLDs).
    Otherwise fallback to a simple split (last 2 labels as domain+tld).
    """
    if not hostname:
        return ("", "", "")

    try:
        import tldextract  
        ext = tldextract.extract(hostname)
        subdomain = ext.subdomain or ""
        domain = ext.domain or ""
        tld = ext.suffix or ""
        return (subdomain, domain, tld)
    except Exception:
        parts = hostname.split(".")
        if len(parts) >= 3:
            subdomain = ".".join(parts[:-2])
            domain = parts[-2]
            tld = parts[-1]
        elif len(parts) == 2:
            subdomain = ""
            domain = parts[0]
            tld = parts[1]
        else:
            subdomain = ""
            domain = hostname
            tld = ""
        return (subdomain, domain, tld)

def extract_url_info(url: str) -> dict:
    p = urlparse(url)

    hostname = p.hostname or ""
    subdomain, domain, tld = split_host(hostname)


    path = p.path or ""
    file_name = path.split("/")[-1] if path and path != "/" else ""

    # Query pairs
    query_pairs = dict(parse_qsl(p.query, keep_blank_values=True))

    return {
        "url": url,
        "scheme": p.scheme,
        "hostname": hostname,
        "port": p.port,  # None if not explicitly provided
        "tld": tld,
        "domain": domain,
        "subdomain": subdomain,
        "path": path,
        "file_name": file_name,
        "query_pairs": query_pairs,
    }


def fetch_text(url: str, timeout: int = 10) -> str | None:
    """
    Returns body text if fetch succeeds; otherwise None.
    """
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 (URL-Analysis-Assignment)"})
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return raw.decode("utf-8", errors="replace")
    except (HTTPError, URLError, TimeoutError):
        return None

def parse_robots(robots_text: str) -> dict:
    """
    Very practical robots.txt parser:
    - Groups by User-agent lines
    - Collects Disallow paths, and Crawl-delay if present
    Returns:
      {
        "groups": [
           {"agents": [...], "disallow": [...], "crawl_delay": int|float|None}
        ]
      }
    """
    groups = []
    current_agents = []
    current_disallow = []
    current_crawl_delay = None

    def flush_group():
        nonlocal current_agents, current_disallow, current_crawl_delay
        if current_agents:
            groups.append({
                "agents": current_agents,
                "disallow": current_disallow,
                "crawl_delay": current_crawl_delay
            })
        current_agents = []
        current_disallow = []
        current_crawl_delay = None

    for line in robots_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        if "#" in line:
            line = line.split("#", 1)[0].strip()

        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()

        if key == "user-agent":

            if current_disallow or current_crawl_delay is not None:
                flush_group()
            current_agents.append(value)

        elif key == "disallow":
            if value != "":
                current_disallow.append(value)

        elif key == "crawl-delay":
            try:
                current_crawl_delay = float(value) if "." in value else int(value)
            except ValueError:
                current_crawl_delay = value  # keep raw if weird

        else:
            pass

    flush_group()
    return {"groups": groups}

def robots_for_host(scheme: str, host: str) -> dict:
    """
    Fetch robots.txt for scheme://host/robots.txt.
    Returns dict with:
      - exists: bool
      - robots_url
      - parsed (if exists)
      - raw (if exists)
    """
    robots_url = f"{scheme}://{host}/robots.txt"
    txt = fetch_text(robots_url)
    if txt is None:
        return {"exists": False, "robots_url": robots_url, "raw": None, "parsed": None}

    parsed = parse_robots(txt)
    return {"exists": True, "robots_url": robots_url, "raw": txt, "parsed": parsed}

def disallowed_full_urls(scheme: str, host: str, disallow_paths: list[str]) -> list[str]:
    base = f"{scheme}://{host}"
    # Ensure disallow path starts with '/'
    full = []
    for p in disallow_paths:
        if not p.startswith("/"):
            p = "/" + p
        full.append(base + p)
    return full


URLS = [
    "https://edition.cnn.com/2025/12/22/media/60-minutes-cecot-bari-weiss-canada-global-tv?iid=cnn_buildContentRecirc_end_recirc&recs_exp=most-popular-article-end&tenant_id=popular.en",
    "https://www.nhm.ac.uk/visit/exhibitions/wildlife-photographer-of-the-year.html",
    "https://is-web.hevra.haifa.ac.il/images/2025_SEM._aa.pdf",
]

def run(urls):
    for url in urls:
        info = extract_url_info(url)
        print("=" * 80)
        print("URL:", info["url"])
        print("TLD:", info["tld"])
        print("Domain:", info["domain"])
        print("Subdomain:", info["subdomain"])
        print("Path:", info["path"])
        print("File name:", info["file_name"])
        print("Query pairs:", info["query_pairs"])
        print("Port:", info["port"])

        # B) robots.txt under the same host (subdomain)
        host = info["hostname"]
        if not host:
            print("\nrobots.txt: cannot check (no hostname)")
            continue

        robots = robots_for_host(info["scheme"], host)
        print("\nrobots.txt URL:", robots["robots_url"])
        if not robots["exists"]:
            print("robots.txt: NOT FOUND (or not reachable).")
            continue

        print("robots.txt: FOUND")

        groups = robots["parsed"]["groups"]

        # B.1 Disallowed full URLs
        all_disallow = []
        for g in groups:
            all_disallow.extend(g["disallow"])
        all_disallow = sorted(set(all_disallow))

        print("\nB.1 Disallowed URLs:")
        if all_disallow:
            for u in disallowed_full_urls(info["scheme"], host, all_disallow):
                print(" -", u)
        else:
            print(" - (none)")

        # B.2 User-agents that are "disallowed" (have at least one Disallow rule)
        disallowed_agents = set()
        for g in groups:
            if g["disallow"]:
                for a in g["agents"]:
                    disallowed_agents.add(a)

        print("\nB.2 User-agents with Disallow rules:")
        if disallowed_agents:
            for a in sorted(disallowed_agents, key=str.lower):
                print(" -", a)
        else:
            print(" - (none)")

        # B.3 Crawl-delay (show per group if exists anywhere)
        print("\nB.3 Crawl-delay (if specified):")
        any_delay = False
        for g in groups:
            if g["crawl_delay"] is not None:
                any_delay = True
                print(f" - agents={g['agents']}  crawl-delay={g['crawl_delay']}")
        if not any_delay:
            print(" - (not specified)")

    print("=" * 80)
    print("Done.")

if __name__ == "__main__":
    run(URLS)
