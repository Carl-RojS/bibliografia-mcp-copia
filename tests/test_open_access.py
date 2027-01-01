"""Contratos de proveedores: enlaces, paginación, vacíos y errores."""

import asyncio
import unittest
from unittest.mock import patch

import httpx

from bibliografia_mcp.client import BibliographyClient
from bibliografia_mcp.server import buscar_articulos, contar_articulos, verificar_fuente, server


ATOM = '''<feed xmlns="http://www.w3.org/2005/Atom"
 xmlns:o="http://a9.com/-/spec/opensearch/1.1/" xmlns:x="http://arxiv.org/schemas/atom">
 <o:totalResults>7</o:totalResults><entry><id>http://arxiv.org/abs/2401.12345v2</id>
 <title>climate</title><author><name>A. Author</name></author><x:doi>10.1234/research</x:doi>
 <link title="pdf" href="http://arxiv.org/pdf/2401.12345v2"/></entry></feed>'''


class OpenAccessTests(unittest.TestCase):
    def client(self, payload, *, xml=False, status=200, credentials=None):
        self.requests = []

        def handler(request):
            self.requests.append(request)
            return httpx.Response(status, text=payload) if xml else httpx.Response(status, json=payload)

        return BibliographyClient(transport=httpx.MockTransport(handler), credential_reader=(credentials or {}).get)

    def test_arxiv_atom_and_pagination(self):
        result = self.client(ATOM, xml=True).search('arxiv', 'all:research AND all:climate', limit=2, page=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(self.requests[0].url.params['start'], '2')
        self.assertEqual(result['total_informado'], 7)
        r = result['registros'][0]
        self.assertEqual(r['pdf_urls'], ['https://arxiv.org/pdf/2401.12345v2'])
        self.assertEqual(r['doi'], '10.1234/research')
        self.assertFalse(r['texto_completo_leido'])
        self.assertIsNone(r['licencia'])

    def test_arxiv_invalid_xml_provider_error_and_http_error(self):
        for payload, status, code in [('<html>', 200, 'invalid_response'),
                                      (ATOM.replace('http://arxiv.org/abs/2401.12345v2', 'http://arxiv.org/api/errors#bad'), 200, 'provider_error'),
                                      ('', 429, 'http_error')]:
            with self.subTest(code=code):
                result = self.client(payload, xml=True, status=status).search('arxiv', 'x')
                self.assertFalse(result['ok'])
                self.assertEqual(result['error']['codigo'], code)

    def test_arxiv_limit_prevents_network(self):
        client = self.client(ATOM, xml=True)
        self.assertFalse(client.search('arxiv', 'x', limit=100, page=301)['ok'])
        self.assertEqual(self.requests, [])

    def test_hal_keeps_fulltext_separate_from_pdf(self):
        result = self.client({'response': {'numFound': 10, 'docs': [
            {'title_s': ['A'], 'uri_s': 'https://hal.science/hal-1', 'fileMain_s': 'https://hal.science/hal-1/document'},
            {'title_s': ['B'], 'fileMain_s': 'https://hal.science/hal-2/file/a.pdf'}]}}).search('hal', 'research', limit=2, page=3)
        self.assertTrue(result['ok'], result)
        self.assertEqual(self.requests[0].url.params['start'], '4')
        self.assertEqual(result['registros'][0]['pdf_urls'], [])
        self.assertIsNotNone(result['registros'][0]['texto_completo_url'])
        self.assertEqual(len(result['registros'][1]['pdf_urls']), 1)

    def test_zenodo_only_exposes_open_pdf_files(self):
        file = {'key': 'article.pdf', 'links': {'self': 'https://zenodo.org/api/records/1/files/article.pdf/content'}}
        records = [{'id': 1, 'metadata': {'title': 'A', 'access_right': access}, 'files': [file]}
                   for access in ('open', 'restricted', 'embargoed')]
        result = self.client({'hits': {'total': {'value': 3, 'relation': 'eq'}, 'hits': records}}).search('zenodo', 'climate', limit=3, page=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(self.requests[0].url.params['page'], '2')
        self.assertEqual([len(r['pdf_urls']) for r in result['registros']], [1, 0, 0])
        result = self.client({'hits': {'total': {'value': 10000, 'relation': 'gte'}, 'hits': []}}).search('zenodo', 'climate')
        self.assertFalse(result['ok'])

    def test_core_requires_key_and_uses_bearer_offset(self):
        client = self.client({})
        result = client.search('core', 'climate')
        self.assertEqual(result['error']['codigo'], 'missing_credentials')
        self.assertEqual(self.requests, [])
        client = self.client({'totalHits': 12, 'results': [{'id': 1, 'downloadUrl': 'https://uni.edu/paper.pdf'}]},
                             credentials={'CORE_API_KEY': 'secret-core-test'})
        result = client.search('core', 'climate', limit=3, page=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(self.requests[0].headers['Authorization'], 'Bearer secret-core-test')
        self.assertEqual(self.requests[0].url.params['offset'], '3')
        self.assertNotIn('secret-core-test', str(result))
        self.assertNotIn('api_key', self.requests[0].url.params)

    def test_doaj_quotes_query_and_distinguishes_html(self):
        payload = {'total': 2, 'results': [{'id': 'abc', 'bibjson': {
            'title': 'climate', 'identifier': [{'type': 'doi', 'id': '10.1234/a'}],
            'link': [{'type': 'fulltext', 'url': 'https://journal.org/article'},
                     {'type': 'fulltext', 'content_type': 'PDF', 'url': 'https://journal.org/download/1'}]}}]}
        result = self.client(payload).search('doaj', 'doi:10.1234/a', limit=2, page=3)
        self.assertTrue(result['ok'], result)
        self.assertIn(b'doi%3A10.1234%2Fa', self.requests[0].url.raw_path)
        self.assertEqual(self.requests[0].url.params['pageSize'], '2')
        self.assertEqual(result['registros'][0]['pdf_urls'], ['https://journal.org/download/1'])

    def test_vufind_both_sources_preserve_unknown_access(self):
        for source, host in [('alicia', 'alicia.concytec.gob.pe'), ('lareferencia', 'buscador.lareferencia.info')]:
            with self.subTest(source=source):
                result = self.client({'status': 'OK', 'resultCount': 8, 'records': [
                    {'id': '1', 'title': 'climate', 'urls': [{'url': 'https://uni.edu/handle/1'}]}]}).search(source, 'research climate', page=2)
                self.assertTrue(result['ok'], result)
                self.assertEqual(self.requests[0].url.host, host)
                self.assertEqual(self.requests[0].url.params['page'], '2')
                self.assertEqual(result['registros'][0]['pdf_urls'], [])
                self.assertIsNone(result['registros'][0]['acceso_abierto'])

    def test_empty_results_and_malformed_responses(self):
        fixtures = {'hal': {'response': {'numFound': 0, 'docs': []}},
                    'zenodo': {'hits': {'total': 0, 'hits': []}},
                    'core': {'totalHits': 0, 'results': []},
                    'doaj': {'total': 0, 'results': []},
                    'alicia': {'status': 'OK', 'resultCount': 0, 'records': []},
                    'lareferencia': {'status': 'OK', 'resultCount': 0, 'records': []}}
        for source, payload in fixtures.items():
            with self.subTest(source=source):
                result = self.client(payload, credentials={'CORE_API_KEY': 'test-key'}).search(source, 'x')
                self.assertTrue(result['ok'], result)
                self.assertEqual(result['total_informado'], 0)
                self.assertEqual(result['registros'], [])
                self.assertFalse(self.client({}, credentials={'CORE_API_KEY': 'test-key'}).search(source, 'x')['ok'])

    def test_all_sources_handle_http_failure(self):
        for source in ('hal', 'zenodo', 'core', 'doaj', 'alicia', 'lareferencia'):
            with self.subTest(source=source):
                result = self.client({}, status=429, credentials={'CORE_API_KEY': 'test-key'}).search(source, 'x')
                self.assertFalse(result['ok'])
                self.assertEqual(result['error']['http_status'], 429)

    def test_mcp_search_count_and_verification_use_new_sources(self):
        client = self.client({'total': 2, 'results': []})
        with patch('bibliografia_mcp.server.BibliographyClient', return_value=client):
            self.assertTrue(buscar_articulos('doaj', 'climate')['ok'])
            count = contar_articulos('doaj', 'climate')
            self.assertEqual(count['total_informado'], 2)
            self.assertNotIn('registros', count)
            self.assertTrue(verificar_fuente('doaj')['ok'])

    def test_mcp_schema_advertises_every_new_source(self):
        tools = asyncio.run(server.list_tools())
        for name in ('buscar_articulos', 'contar_articulos', 'verificar_fuente'):
            tool = next(tool for tool in tools if tool.name == name)
            choices = tool.inputSchema['properties']['fuente']['enum']
            self.assertTrue(set(('arxiv', 'hal', 'zenodo', 'core', 'alicia', 'lareferencia', 'doaj')).issubset(choices))


if __name__ == '__main__':
    unittest.main()
