import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main


class CitationDataTests(unittest.TestCase):
    def setUp(self):
        self.author = {
            'name': 'Example Author', 'scholar_id': 'example', 'citedby': 3,
            'publications': [{'author_pub_id': 'example:paper', 'num_citations': 3}],
        }

    def test_valid_data_matches_existing_website_schema(self):
        result = main.prepare_author(self.author, 'example')
        self.assertEqual(result['publications']['example:paper']['num_citations'], 3)
        self.assertIn('+00:00', result['updated'])
        self.assertIsInstance(self.author['publications'], list)

    def test_zero_citations_are_valid(self):
        self.author['citedby'] = 0
        self.author['publications'][0]['num_citations'] = 0
        self.assertEqual(main.prepare_author(self.author, 'example')['citedby'], 0)

    def test_rejects_wrong_profile_and_incomplete_responses(self):
        for changes in [dict(scholar_id='wrong'), dict(citedby=None),
                        dict(citedby=-1), dict(citedby=True),
                        dict(publications=[]), dict(publications=None),
                        dict(publications=[{'author_pub_id': 'example:paper'}])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                main.prepare_author(dict(self.author, **changes), 'example')

    def test_missing_id_fails_before_network_or_output(self):
        with patch.dict(os.environ, {'GOOGLE_SCHOLAR_ID': ''}), \
                patch.object(sys, 'argv', ['main.py']), \
                patch.object(main, 'fetch_author') as fetch:
            with self.assertRaisesRegex(ValueError, 'GOOGLE_SCHOLAR_ID'):
                main.main()
            fetch.assert_not_called()

    def test_success_writes_both_json_formats(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.dict(os.environ, {'GOOGLE_SCHOLAR_ID': 'example'}), \
                patch.object(sys, 'argv', ['main.py', '--output-dir', directory]), \
                patch.object(main, 'fetch_author', return_value=copy.deepcopy(self.author)):
            main.main()
            data = json.loads((Path(directory) / 'gs_data.json').read_text())
            badge = json.loads((Path(directory) / 'gs_data_shieldsio.json').read_text())
            self.assertEqual(data['citedby'], 3)
            self.assertEqual(badge, {'schemaVersion': 1, 'label': 'citations', 'message': '3'})

    def test_failed_or_incomplete_crawl_preserves_previous_data(self):
        for error in [RuntimeError('blocked'), None]:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as directory:
                previous = Path(directory) / 'gs_data.json'
                previous.write_text('previous good data')
                with patch.dict(os.environ, {'GOOGLE_SCHOLAR_ID': 'example'}), \
                        patch.object(sys, 'argv', ['main.py', '--output-dir', directory]), \
                        patch.object(main, 'fetch_author', side_effect=error,
                                     return_value=dict(self.author, publications=[])):
                    with self.assertRaises((RuntimeError, ValueError)):
                        main.main()
                self.assertEqual(previous.read_text(), 'previous good data')
                self.assertFalse((Path(directory) / 'gs_data_shieldsio.json').exists())


if __name__ == '__main__':
    unittest.main()
