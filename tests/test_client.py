import logging
import unittest
from unittest.mock import patch

import httpx

from bibliografia_mcp.client import BibliographyClient


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.requests = []

    def client(self, payload, status=200, credentials=None):
        def handler(request):
            self.requests.append(request)
            return httpx.Response(status, json=payload)
        return BibliographyClient(
            transport=httpx.MockTransport(handler),
            credential_reader=(credentials or {}).get,
        )

    def test_scopus_paging_and_complete_view_with_token(self):
        client = self.client(
            {'search-results': {'opensearch:totalResults': '63', 'entry': [{'eid': '2-s2.0-1'}]}},
            credentials={'ELSEVIER_API_KEY': 'test-key', 'SCOPUS_INSTTOKEN': 'test-token'},
        )
        result = client.search('scopus', 'TITLE-ABS-KEY(climate)', limit=25, page=2, view='COMPLETE')
        self.assertTrue(result['ok'])
        self.assertEqual(result['total_informado'], 63)
        self.assertEqual(result['recuperados'], 1)
        request = self.requests[0]
        self.assertEqual(request.url.params['start'], '25')
        self.assertEqual(request.url.params['view'], 'COMPLETE')
        self.assertEqual(request.headers['X-ELS-Insttoken'], 'test-token')
        self.assertNotIn('cursor', request.url.params)

    def test_scopus_zero_results_removes_sentinel(self):
        result = self.client(
            {'search-results': {'opensearch:totalResults': '0', 'entry': [{'error': 'Result set was empty'}]}},
            credentials={'ELSEVIER_API_KEY': 'test-key'},
        ).search('scopus', 'climate')
        self.assertTrue(result['ok'])
        self.assertEqual(result['registros'], [])

    def test_authentication_error_never_echoes_key(self):
        result = self.client(
            {'error': 'secret-in-response'}, status=401,
            credentials={'WOS_API_KEY': 'secret-in-response'},
        ).search('wos', 'TS=(climate)')
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['http_status'], 401)
        self.assertNotIn('secret-in-response', str(result))

    def test_transport_logs_never_contain_query_key(self):
        messages = []

        class Capture(logging.Handler):
            def emit(self, record):
                messages.append(record.getMessage())

        root = logging.getLogger()
        handler = Capture()
        previous_level = root.level
        root.setLevel(logging.INFO)
        root.addHandler(handler)
        try:
            self.client(
                {'search_metadata': {'status': 'Success'}, 'organic_results': []},
                credentials={'SERPAPI_API_KEY': 'sensitive-test-key'},
            ).search('scholar', 'climate')
        finally:
            root.removeHandler(handler)
            root.setLevel(previous_level)
        self.assertNotIn('sensitive-test-key', '\n'.join(messages))

    def test_scholar_count_is_estimated_and_uses_offset(self):
        result = self.client(
            {'search_metadata': {'status': 'Success'}, 'search_information': {'total_results': 200},
             'organic_results': [{'title': 'Example'}]},
            credentials={'SERPAPI_API_KEY': 'test-key'},
        ).search('scholar', 'machine learning', limit=10, page=2, year_from=2021, year_to=2026)
        self.assertTrue(result['total_es_estimado'])
        self.assertEqual(self.requests[0].url.params['start'], '10')
        self.assertEqual(self.requests[0].url.params['as_ylo'], '2021')
        self.assertNotIn('test-key', str(result))

    def test_provider_error_inside_successful_http(self):
        result = self.client({'error': 'Invalid API key'}, credentials={'SERPAPI_API_KEY': 'test-key'}).search('scholar', 'x')
        self.assertFalse(result['ok'])

    def test_invalid_pagination_does_not_call_provider(self):
        client = self.client({}, credentials={'ELSEVIER_API_KEY': 'test-key'})
        result = client.search('scopus', 'x', limit=25, page=201)
        self.assertFalse(result['ok'])
        self.assertEqual(self.requests, [])

    def test_wos_native_page_and_total(self):
        result = self.client(
            {'metadata': {'total': 12}, 'hits': [{'uid': 'WOS:1'}]},
            credentials={'WOS_API_KEY': 'test-key'},
        ).search('wos', 'TS=(climate)', limit=5, page=2)
        self.assertEqual(self.requests[0].url.params['page'], '2')
        self.assertEqual(result['total_informado'], 12)
        self.assertTrue(result['fecha_lima'].endswith('-05:00'))

    def test_ieee_uses_one_based_start(self):
        result = self.client(
            {'total_records': 16, 'articles': [{'title': 'Example'}]},
            credentials={'IEEE_API_KEY': 'test-key'},
        ).search('ieee', 'machine learning', limit=5, page=2)
        self.assertTrue(result['ok'])
        self.assertEqual(self.requests[0].url.params['start_record'], '6')

    def test_sciencedirect_uses_native_put(self):
        result = self.client(
            {'resultsFound': 1, 'results': [{'title': 'Example'}]},
            credentials={'ELSEVIER_API_KEY': 'test-key'},
        ).search('sciencedirect', 'machine learning', limit=10)
        self.assertTrue(result['ok'])
        self.assertEqual(self.requests[0].method, 'PUT')

    def test_redalyc_reports_limitation_without_request(self):
        result = self.client({}).search('redalyc', 'climate')
        self.assertFalse(result['ok'])
        self.assertEqual(self.requests, [])

    def test_crossref_doi_is_quoted(self):
        result = self.client({'message': {'DOI': '10.1234/example'}}).metadata('10.1234/example', 'crossref')
        self.assertTrue(result['ok'])
        self.assertEqual(result['registros'][0]['DOI'], '10.1234/example')

    def test_scopus_metadata_uses_complete_abstract_endpoint(self):
        result = self.client(
            {'abstracts-retrieval-response': {'coredata': {'dc:title': 'Example'}}},
            credentials={'ELSEVIER_API_KEY': 'test-key'},
        ).metadata('10.1234/example', 'scopus')
        self.assertTrue(result['ok'])
        self.assertIn('/abstract/doi/', self.requests[0].url.path)
        self.assertEqual(self.requests[0].url.params['view'], 'FULL')


if __name__ == '__main__':
    unittest.main()
