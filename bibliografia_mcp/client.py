"""Adaptadores de las fuentes bibliográficas y respuestas reproducibles."""

from datetime import datetime, timezone
import logging
import re
from typing import Callable
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from .credentials import read_credential
from .open_access import OA_SOURCES, search_open_access


# SerpApi e IEEE requieren la clave en parámetros. Sus URLs no deben registrarse.
logging.getLogger("httpx").disabled = True
logging.getLogger("httpcore").disabled = True


SOURCES = {
    **OA_SOURCES,
    "scopus": {"name": "Scopus", "keys": ["ELSEVIER_API_KEY", "SCOPUS_API_KEY"], "max": 200},
    "scholar": {"name": "Google Académico mediante SerpApi", "keys": ["SERPAPI_API_KEY"], "max": 20},
    "wos": {"name": "Web of Science Starter", "keys": ["WOS_API_KEY"], "max": 50},
    "ieee": {"name": "IEEE Xplore", "keys": ["IEEE_API_KEY"], "max": 200},
    "crossref": {"name": "Crossref", "keys": [], "max": 200},
    "openalex": {"name": "OpenAlex", "keys": ["OPENALEX_API_KEY"], "max": 200, "optional_key": True},
    "scielo": {"name": "SciELO ArticleMeta por PID", "keys": [], "max": 1},
    "scielo-coleccion": {"name": "SciELO ArticleMeta por colección", "keys": [], "max": 100},
    "sciencedirect": {"name": "ScienceDirect Search API v2", "keys": ["ELSEVIER_API_KEY", "SCOPUS_API_KEY"], "max": 100},
    "redalyc": {"name": "Redalyc API", "keys": ["REDALYC_API_KEY"], "max": 1},
}
TOKEN_NAMES = ("SCOPUS_INSTTOKEN", "SCOPUS_INST_TOKEN", "ELSEVIER_INST_TOKEN", "ELSEVIER_INSTTOKEN")


class BibliographyError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.status = status


class BibliographyClient:
    def __init__(self, transport=None, credential_reader: Callable = read_credential):
        self.transport = transport
        self.read_credential = credential_reader

    def sources(self) -> list[dict]:
        """La presencia de una clave no acredita acceso al proveedor."""
        result = []
        for source, settings in SOURCES.items():
            keys = settings["keys"]
            result.append({
                "fuente": source,
                "nombre": settings["name"],
                "variables": keys,
                "clave_configurada": any(self.read_credential(key) for key in keys),
                "clave_opcional": settings.get("optional_key", False),
                "limite_por_pagina": settings["max"],
                "estado": "conexión directa pendiente de HTTPS válido" if source == "redalyc" else "sin verificar en esta llamada",
                "capacidad": "colección o PID, sin búsqueda temática" if source.startswith("scielo") else "búsqueda bibliográfica",
            })
        return result

    def _key(self, source):
        settings = SOURCES[source]
        key = next((value for name in settings["keys"] if (value := self.read_credential(name))), None)
        if settings["keys"] and not key and not settings.get("optional_key"):
            raise BibliographyError("missing_credentials", "Falta configurar " + " o ".join(settings["keys"]) + ".")
        return key

    def _headers(self, source):
        key = self._key(source)
        if source in ("scopus", "sciencedirect"):
            headers = {"X-ELS-APIKey": key}
            token = next((value for name in TOKEN_NAMES if (value := self.read_credential(name))), None)
            if token:
                headers["X-ELS-Insttoken"] = token
            return headers
        if source == "wos":
            return {"X-ApiKey": key}
        if source in ("openalex", "core") and key:
            return {"Authorization": "Bearer " + key}
        return {}

    def _json(self, url, *, params=None, headers=None, body=None):
        try:
            with httpx.Client(transport=self.transport, timeout=30, follow_redirects=False) as client:
                response = client.request(
                    "PUT" if body is not None else "GET", url, params=params,
                    headers={"Accept": "application/json", "User-Agent": "bibliografia-mcp/0.1", **(headers or {})},
                    json=body,
                )
                if response.status_code >= 300:
                    raise BibliographyError("http_error", "El proveedor rechazó la solicitud.", response.status_code)
                data = response.json()
        except httpx.RequestError:
            raise BibliographyError("connection_error", "No se pudo establecer una conexión HTTPS válida con el proveedor.") from None
        except ValueError:
            raise BibliographyError("invalid_response", "El proveedor devolvió una respuesta que no es JSON válido.") from None
        if isinstance(data, dict) and any(field in data for field in ("error", "error_response", "service-error")):
            raise BibliographyError("provider_error", "El proveedor informó un error dentro de la respuesta.")
        return data

    def _redact(self, value):
        names = {name for source in SOURCES.values() for name in source["keys"]} | set(TOKEN_NAMES)
        secrets = [key for name in names if (key := self.read_credential(name)) and len(key) >= 6]

        def clean(item):
            if isinstance(item, str):
                for secret in secrets:
                    item = item.replace(secret, "[CREDENCIAL OMITIDA]")
                return item
            if isinstance(item, dict):
                return {key: clean(val) for key, val in item.items() if key.lower() not in ("api_key", "apikey", "x-apikey", "x-els-apikey")}
            if isinstance(item, list):
                return [clean(val) for val in item]
            return item
        return clean(value)

    def _envelope(self, source, query):
        now = datetime.now(timezone.utc)
        return {
            "fuente": source, "consulta": query,
            "fecha_consulta_utc": now.isoformat(),
            "fecha_lima": now.astimezone(ZoneInfo("America/Lima")).isoformat(),
        }

    def _failure(self, envelope, error):
        message = str(error)
        if error.status == 401:
            message = "El proveedor rechazó la autenticación o autorización. Revisar credencial y habilitación de esta API."
        if error.status == 403:
            message = "Acceso denegado para este recurso o vista. Revisar permisos institucionales y, en Elsevier, el token institucional."
        if error.status == 429:
            message = "Cuota o límite de solicitudes excedido. Reintentar después del período indicado por el proveedor."
        return {**envelope, "ok": False, "error": {"codigo": error.code, "http_status": error.status, "mensaje": message}}

    def search(self, source, query, *, limit=5, page=1, offset=None, year_from=None,
               year_to=None, collection=None, view="STANDARD"):
        envelope = self._envelope(source, query)
        try:
            if source not in SOURCES:
                raise BibliographyError("invalid_input", "Fuente no admitida.")
            if not isinstance(query, str) or not query.strip():
                raise BibliographyError("invalid_input", "Indica una consulta.")
            if source == "redalyc":
                raise BibliographyError("https_unavailable", "La API de Redalyc requiere confirmar un endpoint HTTPS válido. No se envió la clave.")
            if limit < 1 or limit > SOURCES[source]["max"] or page < 1:
                raise BibliographyError("invalid_input", "Límite o página fuera del rango permitido para esta fuente.")
            start = (page - 1) * limit
            if offset is not None:
                if source != "scholar" or page != 1 or offset < 0:
                    raise BibliographyError("invalid_input", "inicio se admite solo para Scholar con pagina=1 y valor no negativo.")
                start = offset
            if source != "scholar" and (year_from is not None or year_to is not None):
                raise BibliographyError("invalid_input", "Los años se indican dentro de la consulta de cada fuente. desde/hasta se aplican solo a Scholar.")
            if year_from is not None and year_to is not None and year_from > year_to:
                raise BibliographyError("invalid_input", "El año inicial debe ser menor o igual al final.")
            if bool(collection) != (source == "scielo"):
                raise BibliographyError("invalid_input", "Indica coleccion únicamente al consultar un PID de SciELO.")
            records, total, estimated = self._search(source, query.strip(), limit, page, start, year_from, year_to, collection, view)
            result = {**envelope, "ok": True, "total_informado": total, "total_es_estimado": estimated,
                      "registros": records, "recuperados": len(records), "pagina": page,
                      "inicio": start, "limite": limit, "advertencias": []}
            if total is not None and len(records) < total:
                result["advertencias"].append("Se recuperó una página. Los registros devueltos son menos que el total informado.")
            if estimated:
                result["advertencias"].append("El total de Google Académico es estimado y puede variar.")
            if source.startswith("scielo"):
                result["advertencias"].append("ArticleMeta permite consultar colecciones o PID. La consulta no es una búsqueda temática.")
            if source in OA_SOURCES:
                result["advertencias"].append("Los enlaces no acreditan descarga, lectura ni licencia de redistribución. El total incluye registros sin PDF; no se ha filtrado por disponibilidad.")
            if source == "arxiv":
                result["advertencias"].append("arXiv incluye preprints y no realiza revisión por pares. Deja al menos 3 segundos entre solicitudes a su API.")
            return self._redact(result)
        except BibliographyError as error:
            return self._failure(envelope, error)
        except (KeyError, TypeError, ValueError):
            return self._failure(envelope, BibliographyError("invalid_response", "La respuesta no contiene los campos esperados."))

    def _search(self, source, query, limit, page, start, year_from, year_to, collection, view):
        if source in OA_SOURCES:
            return search_open_access(self, source, query, limit, page, start)
        if source == "scopus":
            if view not in ("STANDARD", "COMPLETE") or (view == "COMPLETE" and limit > 25) or start + limit > 5000:
                raise BibliographyError("invalid_input", "Scopus admite STANDARD hasta 200, COMPLETE hasta 25, y start con tope de 5000 registros.")
            data = self._json("https://api.elsevier.com/content/search/scopus",
                              params={"query": query, "view": view, "count": limit, "start": start},
                              headers=self._headers(source))["search-results"]
            total = int(data["opensearch:totalResults"])
            records = data.get("entry", []) if total else []
            if any("error" in entry for entry in records):
                raise BibliographyError("provider_error", "Scopus devolvió una entrada de error.")
            return records, total, False
        if source == "wos":
            data = self._json("https://api.clarivate.com/apis/wos-starter/v1/documents",
                              params={"q": query, "db": "WOS", "limit": limit, "page": page},
                              headers=self._headers(source))
            return data.get("hits", []), int(data["metadata"]["total"]), False
        if source == "ieee":
            data = self._json("https://ieeexploreapi.ieee.org/api/v1/search/articles",
                              params={"querytext": query, "max_records": limit, "start_record": start + 1, "apikey": self._key(source)})
            return data.get("articles", []), int(data["total_records"]), False
        if source == "scholar":
            params = {"engine": "google_scholar", "q": query, "num": limit, "start": start, "hl": "es", "api_key": self._key(source)}
            if year_from is not None:
                params["as_ylo"] = year_from
            if year_to is not None:
                params["as_yhi"] = year_to
            data = self._json("https://serpapi.com/search", params=params)
            if data.get("search_metadata", {}).get("status") != "Success":
                raise BibliographyError("provider_error", "SerpApi no completó la búsqueda.")
            total = data.get("search_information", {}).get("total_results")
            return data.get("organic_results", []), total, True
        if source == "crossref":
            data = self._json("https://api.crossref.org/works", params={"query.bibliographic": query, "rows": limit, "offset": start})["message"]
            return data.get("items", []), int(data["total-results"]), False
        if source == "openalex":
            data = self._json("https://api.openalex.org/works", params={"search": query, "per_page": limit, "page": page}, headers=self._headers(source))
            return data.get("results", []), int(data["meta"]["count"]), False
        if source == "sciencedirect":
            if len(query) > 250 or limit not in (10, 25, 50, 100) or start + limit > 6000:
                raise BibliographyError("invalid_input", "ScienceDirect requiere límite 10, 25, 50 o 100, consulta hasta 250 caracteres y tope de 6000 registros.")
            data = self._json("https://api.elsevier.com/content/search/sciencedirect", headers=self._headers(source),
                              body={"qs": query, "display": {"show": limit, "offset": start}})
            return data.get("results", []), int(data["resultsFound"]), False
        if source == "scielo-coleccion":
            data = self._json("https://articlemeta.scielo.org/api/v1/article/identifiers/", params={"collection": query, "limit": limit, "offset": start})
            records = data["objects"] if isinstance(data, dict) else data
            return records, None, False
        if page != 1:
            raise BibliographyError("invalid_input", "La consulta por PID solo tiene una página.")
        data = self._json("https://articlemeta.scielo.org/api/v1/article/", params={"code": query, "collection": collection})
        return [data] if data else [], 1 if data else 0, False

    def metadata(self, doi, source="crossref"):
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.I)
        envelope = self._envelope(source, doi)
        try:
            if not re.fullmatch(r"10\.\d{4,9}/\S+", doi, flags=re.I):
                raise BibliographyError("invalid_input", "Indica un DOI válido.")
            encoded = quote(doi, safe="")
            if source == "crossref":
                data = self._json("https://api.crossref.org/works/" + encoded)["message"]
            elif source == "scopus":
                data = self._json("https://api.elsevier.com/content/abstract/doi/" + encoded,
                                  params={"view": "FULL"}, headers=self._headers(source))["abstracts-retrieval-response"]
            elif source == "openalex":
                data = self._json("https://api.openalex.org/works/https://doi.org/" + encoded, headers=self._headers(source))
            else:
                raise BibliographyError("invalid_input", "Metadatos por DOI disponibles en crossref, scopus y openalex.")
            return self._redact({**envelope, "ok": True, "registros": [data], "recuperados": 1})
        except BibliographyError as error:
            return self._failure(envelope, error)
        except (ValueError, TypeError, KeyError):
            return self._failure(envelope, BibliographyError("invalid_response", "El proveedor no devolvió los metadatos esperados."))
