"""Prueba manual del protocolo MCP con credenciales locales y consultas mínimas.

No se ejecuta como parte de unittest. Consume una solicitud por fuente.
"""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    parameters = StdioServerParameters(command=sys.executable, args=["-m", "bibliografia_mcp.server"])
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            print(json.dumps({"herramientas": [tool.name for tool in tools.tools]}))
            sources = ["scopus", "scholar", "wos", "ieee", "crossref", "openalex", "scielo-coleccion", "sciencedirect", "redalyc"]
            for source in sources:
                result = await session.call_tool("verificar_fuente", {"fuente": source})
                data = result.structuredContent
                if data is None:
                    data = json.loads(next(block.text for block in result.content if block.type == "text"))
                print(json.dumps({"fuente": source, "resultado": data}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
