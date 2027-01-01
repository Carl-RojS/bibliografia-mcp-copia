"""Herramientas MCP que utilizan los adaptadores de las fuentes."""

from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .client import BibliographyClient


Source = Literal["scopus", "scholar", "wos", "ieee", "crossref", "openalex", "scielo", "scielo-coleccion", "sciencedirect", "redalyc", "doi", "arxiv", "hal", "zenodo", "core", "lareferencia", "alicia", "doaj"]
server = FastMCP("Bibliografía de la tesis")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)


@server.tool(annotations=READ_ONLY)
def listar_fuentes() -> dict:
    """Lista capacidades y presencia de credenciales sin mostrarlas. No consume cuotas."""
    return {"fuentes": BibliographyClient().sources(), "nota": "Una clave configurada requiere una prueba para confirmar acceso."}


@server.tool(annotations=READ_ONLY)
def buscar_articulos(
    fuente: Source, consulta: str, desde: int | None = None, hasta: int | None = None,
    inicio: int | None = None, coleccion: str | None = None, limite: int | None = None,
    pagina: int = 1, vista: Literal["STANDARD", "COMPLETE"] = "STANDARD",
) -> dict:
    """Busca una página con consulta, fecha Lima, total y registros del proveedor.

    Scopus usa TITLE-ABS-KEY y filtros PUBYEAR, LANGUAGE, DOCTYPE dentro de la
    ecuación. COMPLETE admite hasta 25 registros y requiere permisos adicionales.
    Web of Science usa TS= y PY=. Scholar usa texto libre, desde/hasta e inicio.
    Scholar informa totales estimados. SciELO solo consulta colección o PID.
    arXiv usa all:machine AND all:learning. HAL, Zenodo, CORE y DOAJ usan su
    sintaxis nativa; ALICIA y LA Referencia usan AllFields de VuFind. Las siete
    fuentes añaden pdf_urls y metadatos_originales; un enlace no acredita lectura.
    ScienceDirect requiere limite=10,25,50,100. No hay exportación automática,
    eliminación de duplicados ni cambios de las plantillas PRISMA.
    """
    client = BibliographyClient()
    if fuente == "doi":
        return client.metadata(consulta, "crossref")
    if limite is None:
        limite = {"sciencedirect": 10, "scielo": 1}.get(fuente, 5)
    return client.search(fuente, consulta, limit=limite, page=pagina, offset=inicio,
                         year_from=desde, year_to=hasta, collection=coleccion, view=vista)


@server.tool(annotations=READ_ONLY)
def contar_articulos(fuente: Source, consulta: str, desde: int | None = None, hasta: int | None = None) -> dict:
    """Devuelve el total del proveedor para la ecuación exacta. Consume una solicitud.

    El conteo de Scholar es estimado. SciELO ArticleMeta no informa total temático.
    """
    result = buscar_articulos(fuente, consulta, desde=desde, hasta=hasta,
                              limite=10 if fuente == "sciencedirect" else 1)
    result.pop("registros", None)
    return result


@server.tool(annotations=READ_ONLY)
def obtener_metadatos(doi: str, fuente: Literal["crossref", "scopus", "openalex"] = "crossref") -> dict:
    """Obtiene metadatos por DOI. Scopus solicita FULL sin sustituir la vista si falla.

    Los campos ausentes permanecen ausentes. El resumen y las palabras clave
    dependen de permisos y de lo que entregue el proveedor.
    """
    return BibliographyClient().metadata(doi, fuente)


@server.tool(annotations=READ_ONLY)
def localizar_texto_completo(doi: str) -> dict:
    """Busca ubicaciones de acceso abierto en OpenAlex por DOI.

    Los enlaces se devuelven sin descargar documentos. Una ubicación abierta
    necesita verificación del PDF y de su identidad antes de analizar el estudio.
    """
    result = BibliographyClient().metadata(doi, "openalex")
    if not result["ok"]:
        return result
    work = result.pop("registros")[0]
    locations = [location for location in (work.get("locations") or []) if location.get("is_oa")]
    result["ubicaciones_abiertas"] = [
        {"pdf_url": location.get("pdf_url"), "pagina": location.get("landing_page_url"),
         "licencia": location.get("license"), "version": location.get("version")}
        for location in locations
    ]
    result["texto_completo_leido"] = False
    result["nota"] = "La descarga y la lectura del documento se realizan después de verificar el enlace."
    return result


@server.tool(annotations=READ_ONLY)
def verificar_fuente(fuente: Source) -> dict:
    """Prueba una fuente con una consulta mínima y devuelve su estado real. Consume cuota."""
    queries = {"scopus": "TITLE-ABS-KEY(climate)", "wos": "TS=(climate)",
               "scielo-coleccion": "per", "doi": "10.1038/nature12373"}
    if fuente == "scielo":
        return {"fuente": fuente, "ok": False, "error": {"codigo": "pid_required", "mensaje": "Usa buscar_articulos con PID y coleccion para comprobar esta fuente."}}
    result = buscar_articulos(fuente, queries.get(fuente, "climate"),
                              limite=10 if fuente == "sciencedirect" else 1)
    result.pop("registros", None)
    return result


def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
