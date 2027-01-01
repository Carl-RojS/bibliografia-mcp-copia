# MCP bibliográfico personal

Alcance aprobado el 3 de diciembre de 2026. Repositorio privado `Carl-RojS/bibliografia-mcp`.

Servidor Python con transporte stdio para Codex. Incluye la herramienta `buscar_articulos`. Cada proveedor recibe su propia sintaxis de consulta. Se registran fecha UTC y fecha de Lima, consulta, total informado, registros recuperados y paginación. Los totales de Scholar se identifican como estimaciones. Los errores de autenticación conservan su código HTTP sin revelar credenciales.

Fuentes verificables mediante el mismo servidor: Scopus, Scholar mediante SerpApi, Web of Science Starter, IEEE Xplore, Crossref, OpenAlex y SciELO ArticleMeta. ScienceDirect queda disponible con sus permisos actuales. Redalyc figura con su limitación HTTPS y no envía credenciales por HTTP. SciELO consulta colecciones o identificadores, con esa capacidad identificada expresamente.

Herramientas para listar capacidades y claves configuradas, verificar una fuente, buscar una página, consultar conteos y recuperar metadatos por DOI. Los metadatos de OpenAlex permiten localizar enlaces de acceso abierto. La disponibilidad de enlaces no acredita lectura del texto completo.

Se reutilizan los endpoints, campos y credenciales del conector existente. Se eliminan la dependencia de subprocess y la importación obligatoria de winreg para permitir ejecutar el paquete en Windows, Linux y macOS. Las claves se leen en cada llamada desde variables de entorno, con respaldo del registro del usuario en Windows. Los tokens institucionales de Elsevier son opcionales. Los resultados y las claves permanecen fuera del repositorio.

La publicación incluye código, pruebas y documentación de instalación. 

La implementación local existente permite reutilizar Python y FastMCP sin infraestructura remota. Es la opción adoptada. Un servidor remoto añadiría alojamiento y gestión de credenciales. Un conjunto de servidores independientes multiplicaría las configuraciones del cliente.
