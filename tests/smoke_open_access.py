"""Prueba MCP opcional. Sin argumentos solo verifica handshake y esquema.

Con --sources hal zenodo ... consume una búsqueda real por fuente.
No descarga archivos ni imprime credenciales o metadatos completos.
"""

import argparse
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SOURCES = ('arxiv', 'hal', 'zenodo', 'core', 'doaj', 'alicia', 'lareferencia')


async def main(sources):
    parameters = StdioServerParameters(command=sys.executable, args=['-m', 'bibliografia_mcp.server'])
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            for name in ('buscar_articulos', 'contar_articulos', 'verificar_fuente'):
                tool = next(t for t in tools.tools if t.name == name)
                assert set(SOURCES).issubset(tool.inputSchema['properties']['fuente']['enum'])
            print(json.dumps({'handshake': 'ok', 'fuentes_nuevas_en_esquema': list(SOURCES)}), flush=True)
            for source in sources:
                query = 'all:machine AND all:learning' if source == 'arxiv' else 'machine AND learning'
                result = await session.call_tool('buscar_articulos', {'fuente': source, 'consulta': query, 'limite': 2})
                data = result.structuredContent
                if data is None:
                    data = json.loads(next(block.text for block in result.content if block.type == 'text'))
                records = data.pop('registros', [])
                data['registros_con_enlace_pdf'] = sum(bool(r['pdf_urls']) for r in records)
                print(json.dumps(data, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', nargs='+', choices=SOURCES, default=[])
    asyncio.run(main(parser.parse_args().sources))
