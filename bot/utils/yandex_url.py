from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def canonicalize_yandex_url(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


def extract_url_parameters(url: str) -> dict[str, str]:
    parameters: dict[str, str] = {}
    for key, value in parse_qsl(urlsplit(url).query, keep_blank_values=True):
        if key:
            parameters[key] = value
    return parameters


def add_parameter_to_url(
    canonical_url: str,
    key: str,
    value: str,
) -> str:
    parts = urlsplit(canonical_url)
    query = urlencode([(key, value)])
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))
