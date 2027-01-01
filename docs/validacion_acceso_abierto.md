# Integración de repositorios de acceso abierto

Validación realizada el 13 de diciembre de 2026, zona America/Lima. Versión 0.2.0.

Objetivo: incorporar arXiv, HAL, Zenodo, CORE, LA Referencia, ALICIA y DOAJ al buscador MCP existente, con consulta nativa, conteo, paginación y localización de enlaces informados por cada proveedor.

Se conservaron las herramientas y el comportamiento de las fuentes anteriores. Las siete nuevas fuentes se exponen en buscar_articulos, contar_articulos, verificar_fuente y listar_fuentes. Los registros añaden campos comunes de enlaces y conservan los metadatos originales. La existencia de una página o un archivo no acredita revisión por pares, lectura, elegibilidad ni permiso de redistribución.

## Verificación automatizada

`python -m unittest discover -s tests -v`: **25 pruebas aprobadas**, incluidas las 13 anteriores. Casos nuevos: Atom de arXiv y sus errores, esquema MCP de las siete fuentes, paginación, enlaces PDF y HTML, depósitos restringidos y embargados, CORE sin clave, encabezado Bearer, respuestas vacías y HTTP 429.

`python tests/smoke_open_access.py`: handshake stdio y esquema MCP comprobados con el mismo Python del servidor registrado en Codex. Se confirmó que esa instalación editable importa esta copia local y expone la versión 0.2.0.

## Pruebas reales

Consulta de prueba; dos registros por fuente mediante una sesión MCP nueva. Los totales son una observación de la prueba, no una búsqueda formal PRISMA.

| Fuente | Resultado | Total observado |
|---|---|---:|
| HAL | Búsqueda correcta; enlaces de texto completo | 67 |
| Zenodo | Búsqueda correcta; dos enlaces PDF en la muestra | 426 |
| DOAJ | Búsqueda correcta; enlaces editoriales | 369 |
| ALICIA | Búsqueda correcta; enlaces a las fuentes originales | 5 |
| LA Referencia | Búsqueda correcta; enlaces a las fuentes originales | 53 |
| CORE | Configuración pendiente: CORE_API_KEY ausente | — |
| arXiv | Consulta temática no verificada: HTTP 429 y posterior error de conexión | — |

Se comprobaron además las páginas 1 y 2 con un registro por página en HAL, Zenodo, DOAJ, ALICIA y LA Referencia: las cinco devolvieron registros diferentes y conservaron el total.

El endpoint de arXiv respondió inicialmente HTTP 200 con un feed Atom para una consulta de prueba, pero la prueba del adaptador para otra consulta temática recibió HTTP 429 y después un error de conexión. Su parser y paginación están comprobados con respuestas controladas; falta repetir la consulta real cuando el servicio esté disponible. No hay reintentos automáticos ni vías para omitir los límites.

CORE requiere una clave propia. El adaptador está cubierto por pruebas controladas; falta la validación autenticada. El intento público inicial sin clave recibió HTTP 429 y no acredita acceso a su API.

## Próximo paso

Abrir una sesión nueva de Codex para cargar las opciones del esquema MCP actualizado. Configurar CORE_API_KEY cuando el titular disponga de ella y ejecutar verificar_fuente con core. Repetir verificar_fuente con arxiv cuando se restablezca el acceso. Descargar y cotejar los documentos es una etapa posterior.
