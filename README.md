# Bibliografía MCP

Servidor MCP personal para consultar varias fuentes bibliográficas desde Codex. Ejecuta las solicitudes en el equipo del usuario con sus credenciales y registra la consulta, fecha de Lima, total informado y número recuperado.

## Vista rápida

**Qué hace:** busca y cuenta artículos, consulta metadatos por DOI y localiza ubicaciones de texto completo abierto, según la fuente.

**Tecnología:** Python 3.11+ y Model Context Protocol (MCP) sobre stdio, integrado con Codex.

**Acceso:** algunas fuentes son públicas; otras requieren credenciales o permisos del proveedor.

[Instalación](#instalación) · [Credenciales](#credenciales) · [Herramientas](#herramientas)

## Ejemplo de uso

Tras la [instalación](#instalación), abre una sesión nueva de Codex y solicita, por ejemplo:

> Busca en arXiv artículos sobre aprendizaje automático.

Codex puede usar `buscar_articulos` a través del servidor local. La consulta y los resultados dependen de la fuente; consulta los [ejemplos de acceso abierto](#repositorios-de-acceso-abierto).

## Fuentes


| Fuente | Consulta | Credencial |
|---|---|---|
| Scopus | Ecuación avanzada, STANDARD o COMPLETE | ELSEVIER_API_KEY o SCOPUS_API_KEY |
| Google Académico mediante SerpApi | Texto libre y filtros de años | SERPAPI_API_KEY |
| Web of Science Starter | Ecuación avanzada | WOS_API_KEY |
| IEEE Xplore | Consulta bibliográfica | IEEE_API_KEY |
| Crossref | Texto o DOI | Acceso público |
| OpenAlex | Texto o DOI, ubicaciones abiertas | OPENALEX_API_KEY opcional para consultas básicas |
| SciELO ArticleMeta | Identificadores de colección o metadatos por PID | Acceso público |
| ScienceDirect Search v2 | Consulta de texto | Clave Elsevier y permisos de esa API |
| Redalyc | Estado de la conexión directa | Pendiente de confirmar HTTPS válido |
| arXiv | Consulta nativa, Atom, enlaces PDF y DOI cuando existe | Acceso público |
| HAL | Consulta Solr, archivos y enlaces al documento | Acceso público |
| Zenodo | Consulta nativa, archivos PDF públicos y licencia | Acceso público |
| CORE API v3 | Consulta nativa y ubicaciones de texto completo | CORE_API_KEY |
| LA Referencia | Búsqueda AllFields mediante VuFind | Acceso público |
| ALICIA–CONCYTEC | Búsqueda AllFields mediante VuFind | Acceso público |
| DOAJ | Búsqueda de artículos y enlaces editoriales | Acceso público |

`listar_fuentes` informa la configuración local. `verificar_fuente` comprueba el acceso con una solicitud real. La presencia de una clave no acredita acceso a esa API.

## Instalación

Requiere Python 3.11 o posterior.

```powershell
git clone https://github.com/Carl-RojS/bibliografia-mcp-copia.git
cd bibliografia-mcp-copia
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
codex mcp add bibliografia-tesis -- "$PWD\.venv\Scripts\python.exe" -m bibliografia_mcp.server
```

En Linux o macOS se usa `.venv/bin/python`. El servidor utiliza stdio y no requiere un puerto abierto, un secreto MCP ni un servicio de alojamiento. Después de cambiar el registro del servidor, abre una sesión nueva de Codex para obtener las herramientas actualizadas.

## Credenciales

El servidor lee las variables de entorno en cada llamada. En Windows también puede leer las variables persistentes del usuario cuando la variable no está presente en el proceso. Si una aplicación mantiene un valor anterior en su entorno, reiníciala después de cambiarlo.

Ejemplo para guardar una clave en Windows sin mostrarla en la consola

```powershell
$claveBibliografia = Read-Host "Pega la clave" -AsSecureString
[Environment]::SetEnvironmentVariable(
    "WOS_API_KEY",
    ([System.Net.NetworkCredential]::new("", $claveBibliografia).Password).Trim(),
    "User"
)
Remove-Variable claveBibliografia
```

Los nombres se documentan en `.env.example`. El servidor no carga ese archivo automáticamente. Los tokens institucionales opcionales se aceptan con los nombres `SCOPUS_INSTTOKEN`, `SCOPUS_INST_TOKEN`, `ELSEVIER_INST_TOKEN` o `ELSEVIER_INSTTOKEN` y se envían únicamente a Elsevier. Los proveedores conservan sus propias cuotas, suscripciones y permisos.

## Herramientas

- `listar_fuentes()` consulta capacidades y credenciales presentes.
- `verificar_fuente(fuente)` realiza una prueba mínima.
- `buscar_articulos(fuente, consulta, limite, pagina, ...)` recupera una página.
- `contar_articulos(fuente, consulta, ...)` informa el total del proveedor.
- `obtener_metadatos(doi, fuente)` consulta Crossref, Scopus o OpenAlex.
- `localizar_texto_completo(doi)` devuelve ubicaciones abiertas informadas por OpenAlex.

Ejemplo de búsqueda Scopus

```json
{
  "fuente": "scopus",
  "consulta": "TITLE-ABS-KEY(machine learning) AND PUBYEAR > 2020 AND PUBYEAR < 2027 AND LANGUAGE(english) AND DOCTYPE(ar)",
  "limite": 25,
  "pagina": 1,
  "vista": "COMPLETE"
}
```

Ejemplo de búsqueda Web of Science

```json
{"fuente": "wos", "consulta": "TS=(machine learning) AND PY=(2021-2026)", "limite": 10, "pagina": 1}
```

Ejemplo de Google Académico

```json
{"fuente": "scholar", "consulta": "machine learning", "desde": 2021, "hasta": 2026, "limite": 10, "pagina": 1}
```

La sintaxis de los proveedores varía. Los filtros de Scopus se incluyen dentro de la ecuación. No se traduce automáticamente la consulta entre fuentes.

## Repositorios de acceso abierto

Las siete fuentes nuevas funcionan con `buscar_articulos`, `contar_articulos` y `verificar_fuente`. Identificadores: `arxiv`, `hal`, `zenodo`, `core`, `lareferencia`, `alicia`, `doaj`.

```json
{"fuente": "arxiv", "consulta": "all:machine AND all:learning", "limite": 5, "pagina": 1}
```

Para las otras seis fuentes se puede empezar con `machine AND learning`. Zenodo también permite, por ejemplo, `access_right:open AND resource_type.type:publication AND machine AND learning`. Las expresiones y los totales son propios de cada proveedor; una misma cadena no garantiza una búsqueda equivalente. Los filtros `desde`/`hasta` siguen siendo exclusivos de Scholar; en las demás fuentes se escriben los años en su sintaxis nativa.

Cada registro nuevo contiene `titulo`, `doi`, `pagina`, `pdf_urls`, `texto_completo_url`, `acceso_abierto`, `licencia`, `texto_completo_leido` y `metadatos_originales`. Los campos no informados quedan en `null` o en una lista vacía. `acceso_abierto=null` significa que la respuesta no permite determinarlo. El título de HAL utiliza la primera variante; las demás se conservan en los metadatos originales.

`pdf_urls` contiene enlaces identificados como PDF por el proveedor o por la extensión de la ruta. Los enlaces de HAL terminados en `/document` y otros enlaces de formato desconocido se conservan como `texto_completo_url`, sin inventar un formato. En Zenodo se exponen como PDF únicamente los archivos de depósitos marcados como abiertos. Los enlaces editoriales de DOAJ y los enlaces institucionales de VuFind pueden requerir abrir otra página para encontrar el PDF. Los enlaces no se descargan ni se verifican automáticamente y no acreditan permiso para redistribuir.

El total informado incluye registros sin PDF. No se aplica un filtro local que cambie ese total, ni se limita automáticamente la búsqueda a artículos: Zenodo, arXiv, HAL, ALICIA y LA Referencia pueden devolver otros tipos de documentos. El tipo original queda disponible para decidir la elegibilidad. arXiv no realiza revisión por pares.

Las fuentes nuevas admiten hasta 100 registros por página en este cliente. arXiv tiene un tope de 30000 resultados por consulta; divide la ecuación si necesitas más. Deja al menos 3 segundos entre llamadas a arXiv. Un error 429 se comunica sin reintentos automáticos. CORE requiere configurar `CORE_API_KEY`; no comparte la clave con otros proveedores. Los errores de acceso conservan el estado HTTP sin presentar la conexión como verificada.

Si el MCP ya está registrado con una instalación editable de esta carpeta, abre una sesión nueva de Codex para cargar el esquema actualizado. Para instalaciones normales, actualiza antes el paquete con `python -m pip install .` en el entorno del servidor.

## Límites y revisión sistemática

Scopus pagina mediante `start`, con un máximo de 5000 registros por consulta. COMPLETE admite hasta 25 por llamada y STANDARD hasta 200. Una denegación de COMPLETE se devuelve como error y requiere revisar los permisos institucionales. ScienceDirect admite límites 10, 25, 50 y 100 en esta implementación. Web of Science admite hasta 50. Los totales de Scholar son estimaciones. SciELO ArticleMeta proporciona colecciones y PID, sin búsqueda temática.

Las respuestas indican cuando la página contiene menos registros que el total. `contar_articulos` consume una solicitud y devuelve el total comunicado por el proveedor. Los campos bibliográficos conservan el formato del proveedor para mantener los metadatos originales. Un campo ausente permanece ausente.

Las consultas piloto y las verificaciones de acceso deben distinguirse de las búsquedas formales del protocolo PRISMA. El cliente que utiliza este MCP debe solicitar la confirmación del investigador entre fases y conservar las ecuaciones exactas y conteos de cada ejecución. Las herramientas no modifican Excel, eliminan duplicados ni cierran decisiones de elegibilidad.

La localización de enlaces abiertos requiere descargar y leer el documento antes de declarar lectura completa. Las restricciones de suscripción y disponibilidad de cada editor siguen aplicándose. La API de Redalyc se mantiene sin enviar credenciales mientras su dirección HTTPS no pueda validarse.

## Verificación

```powershell
python -m unittest discover -s tests -v
```

Las pruebas usan respuestas controladas y cubren paginación, tokens institucionales, vacíos, errores de autenticación y metadatos. Las pruebas reales se ejecutan por separado con las credenciales del equipo. No se incluyen resultados bibliográficos ni PDFs en el repositorio.

Para comprobar el handshake y el esquema MCP sin búsquedas: `python tests/smoke_open_access.py`. Para una prueba real de las fuentes nuevas: `python tests/smoke_open_access.py --sources hal zenodo doaj alicia lareferencia core arxiv`. Esta última consume solicitudes. Véase el [resultado de validación del 13/12/2026](docs/validacion_acceso_abierto.md).

## Documentación de proveedores

- [SDK oficial de MCP para Python](https://github.com/modelcontextprotocol/python-sdk)
- [Elsevier APIs y permisos](https://dev.elsevier.com/support.html)
- [ScienceDirect Search v2](https://dev.elsevier.com/tecdoc_sdsearch_migration.html)
- [Web of Science Starter](https://developer.clarivate.com/apis/wos-starter)
- [Google Scholar mediante SerpApi](https://serpapi.com/google-scholar-api)
- [IEEE Xplore Metadata API](https://developer.ieee.org/docs/read/Metadata_API_responses)
- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
- [OpenAlex API](https://help.openalex.org/api/authentication/)
- [SciELO ArticleMeta](https://github.com/scieloorg/articlemetaapi)
- [arXiv API](https://info.arxiv.org/help/api/user-manual.html)
- [HAL Search API](https://api.archives-ouvertes.fr/docs/search)
- [Zenodo REST API](https://developers.zenodo.org/)
- [CORE API v3](https://api.core.ac.uk/docs/v3)
- [DOAJ API](https://doaj.org/api/docs)
- [ALICIA VuFind API](https://alicia.concytec.gob.pe/vufind/api/v1)
- [LA Referencia VuFind API](https://buscador.lareferencia.info/api/v1)
