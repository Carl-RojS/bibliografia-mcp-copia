"""API públicas de repositorios. Conserva metadatos y distingue PDF de páginas."""

from urllib.parse import quote, urlsplit
import xml.etree.ElementTree as ET

import httpx


OA_SOURCES = {
    "arxiv": {"name": "arXiv", "keys": [], "max": 100},
    "hal": {"name": "HAL", "keys": [], "max": 100},
    "zenodo": {"name": "Zenodo", "keys": [], "max": 100},
    "core": {"name": "CORE API v3", "keys": ["CORE_API_KEY"], "max": 100},
    "lareferencia": {"name": "LA Referencia", "keys": [], "max": 100},
    "alicia": {"name": "ALICIA–CONCYTEC", "keys": [], "max": 100},
    "doaj": {"name": "DOAJ artículos", "keys": [], "max": 100},
}


def _https(url):
    # arXiv Atom aún comunica enlaces de su propio dominio con http.
    if url and url.startswith("http://arxiv.org/"):
        return "https://" + url[7:]
    return url


def _pdf(url):
    return bool(url and urlsplit(url).path.lower().endswith(".pdf"))


def _record(raw, *, title=None, doi=None, page=None, pdfs=None, fulltext=None,
            access=None, license=None):
    if isinstance(title, list):
        title = title[0] if title else None
    return {"titulo": title, "doi": doi, "pagina": page,
            "pdf_urls": list(dict.fromkeys(url for url in (pdfs or []) if url)),
            "texto_completo_url": fulltext, "acceso_abierto": access,
            "licencia": license, "texto_completo_leido": False,
            "metadatos_originales": raw}


def _arxiv(client, query, limit, start):
    from .client import BibliographyError

    if start + limit > 30000:
        raise BibliographyError("invalid_input", "arXiv admite como máximo 30000 resultados por consulta; divide la ecuación.")
    try:
        with httpx.Client(transport=client.transport, timeout=30, follow_redirects=False) as session:
            response = session.get("https://export.arxiv.org/api/query", params={
                "search_query": query, "start": start, "max_results": limit,
                "sortBy": "relevance", "sortOrder": "descending",
            }, headers={"Accept": "application/atom+xml", "User-Agent": "bibliografia-mcp/0.2"})
        if response.status_code >= 300:
            raise BibliographyError("http_error", "arXiv rechazó la solicitud.", response.status_code)
        root = ET.fromstring(response.content)
        ns = {"a": "http://www.w3.org/2005/Atom", "o": "http://a9.com/-/spec/opensearch/1.1/",
              "x": "http://arxiv.org/schemas/atom"}
        if root.tag != "{" + ns["a"] + "}feed":
            raise ValueError("Not an Atom feed")
        records = []
        for entry in root.findall("a:entry", ns):
            identifier = entry.findtext("a:id", namespaces=ns)
            if identifier and "/api/errors" in identifier:
                raise BibliographyError("provider_error", "arXiv informó un error en la consulta.")
            raw = {"id": identifier, "title": entry.findtext("a:title", namespaces=ns),
                   "summary": entry.findtext("a:summary", namespaces=ns),
                   "authors": [a.findtext("a:name", namespaces=ns) for a in entry.findall("a:author", ns)],
                   "published": entry.findtext("a:published", namespaces=ns),
                   "updated": entry.findtext("a:updated", namespaces=ns),
                   "doi": entry.findtext("x:doi", namespaces=ns),
                   "journal_ref": entry.findtext("x:journal_ref", namespaces=ns),
                   "categories": [c.get("term") for c in entry.findall("a:category", ns)],
                   "links": [dict(link.attrib) for link in entry.findall("a:link", ns)]}
            pdfs = [_https(link.get("href")) for link in raw["links"]
                    if link.get("title") == "pdf" or link.get("type") == "application/pdf"]
            records.append(_record(raw, title=raw["title"], doi=raw["doi"], page=_https(identifier), pdfs=pdfs, access=True))
        return records, int(root.findtext("o:totalResults", namespaces=ns)), False
    except httpx.RequestError:
        raise BibliographyError("connection_error", "No se pudo establecer una conexión HTTPS con arXiv.") from None
    except (ET.ParseError, ValueError, TypeError):
        raise BibliographyError("invalid_response", "arXiv no devolvió un feed Atom válido.") from None


def search_open_access(client, source, query, limit, page, start):
    from .client import BibliographyError

    if source == "arxiv":
        return _arxiv(client, query, limit, start)
    if source == "hal":
        data = client._json("https://api.archives-ouvertes.fr/search/", params={
            "q": query, "rows": limit, "start": start, "wt": "json",
            "fl": "halId_s,title_s,authFullName_s,doiId_s,uri_s,fileMain_s,publicationDate_s,docType_s,licence_s,openAccess_bool",
        })["response"]
        records = [_record(r, title=r.get("title_s"), doi=r.get("doiId_s"), page=r.get("uri_s"),
                           pdfs=[r["fileMain_s"]] if _pdf(r.get("fileMain_s")) else [],
                           fulltext=r.get("fileMain_s"), access=r.get("openAccess_bool"), license=r.get("licence_s"))
                   for r in data["docs"]]
        return records, int(data["numFound"]), False
    if source == "zenodo":
        data = client._json("https://zenodo.org/api/records", params={"q": query, "size": limit, "page": page})["hits"]
        total = data["total"]
        if isinstance(total, dict) and total.get("relation", "eq") != "eq":
            raise BibliographyError("invalid_response", "Zenodo devolvió un límite inferior en lugar de un total exacto.")
        records = []
        for r in data["hits"]:
            m = r["metadata"]
            access = m.get("access_right")
            pdfs = [f.get("links", {}).get("self") for f in r.get("files", [])
                    if access == "open" and (f.get("key", "").lower().endswith(".pdf") or f.get("type") == "pdf")]
            records.append(_record(r, title=m.get("title"), doi=m.get("doi") or r.get("doi"),
                                   page=r.get("links", {}).get("html") or r.get("links", {}).get("self_html") or "https://zenodo.org/records/" + str(r["id"]), pdfs=pdfs,
                                   access=None if access is None else access == "open", license=m.get("license")))
        return records, int(total["value"] if isinstance(total, dict) else total), False
    if source == "core":
        data = client._json("https://api.core.ac.uk/v3/search/works/", params={"q": query, "limit": limit, "offset": start},
                            headers=client._headers(source))
        records = [_record(r, title=r.get("title"), doi=r.get("doi"),
                           page="https://core.ac.uk/works/" + str(r["id"]), fulltext=r.get("downloadUrl"),
                           pdfs=[r["downloadUrl"]] if _pdf(r.get("downloadUrl")) else []) for r in data["results"]]
        return records, int(data["totalHits"]), False
    if source == "doaj":
        data = client._json("https://doaj.org/api/search/articles/" + quote(query, safe=""),
                            params={"page": page, "pageSize": limit})
        records = []
        for r in data["results"]:
            b = r["bibjson"]
            links = b.get("link", [])
            pdfs = [link.get("url") for link in links
                    if link.get("content_type", "").lower() == "pdf" or _pdf(link.get("url"))]
            doi = next((i.get("id") for i in b.get("identifier", []) if i.get("type") == "doi"), None)
            records.append(_record(r, title=b.get("title"), doi=doi,
                                   page="https://doaj.org/article/" + r["id"], pdfs=pdfs,
                                   fulltext=next((link.get("url") for link in links if link.get("type") == "fulltext"), None),
                                   access=True, license=b.get("license")))
        return records, int(data["total"]), False
    endpoints = {"alicia": "https://alicia.concytec.gob.pe/vufind/api/v1/search",
                 "lareferencia": "https://buscador.lareferencia.info/api/v1/search"}
    data = client._json(endpoints[source], params={"lookfor": query, "type": "AllFields", "limit": limit, "page": page})
    if data.get("status") != "OK":
        raise BibliographyError("provider_error", "El buscador VuFind no completó la consulta.")
    records = []
    for r in data["records"]:
        urls = [u["url"] for u in r.get("urls", []) if u.get("url")]
        records.append(_record(r, title=r.get("title"), page=urls[0] if urls else None,
                               pdfs=[u for u in urls if _pdf(u)]))
    return records, int(data["resultCount"]), False
