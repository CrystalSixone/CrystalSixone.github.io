import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path


def fetch_author(scholar_id):
    from scholarly import scholarly

    scholarly.set_timeout(30)
    scholarly.set_retries(2)
    author = scholarly.search_author_id(scholar_id)
    scholarly.fill(author, sections=['basics', 'indices', 'counts', 'publications'])
    return author


def prepare_author(author, scholar_id):
    if author.get('scholar_id') != scholar_id:
        raise ValueError('Google Scholar returned a different author profile')
    if type(author.get('citedby')) is not int or author['citedby'] < 0:
        raise ValueError('Google Scholar did not return a valid citation count')
    publications = author.get('publications')
    if not isinstance(publications, list) or not publications:
        raise ValueError('Google Scholar did not return the publication list')
    for publication in publications:
        if (not publication.get('author_pub_id')
                or type(publication.get('num_citations')) is not int
                or publication['num_citations'] < 0):
            raise ValueError('Google Scholar returned incomplete publication data')
    author = dict(author)
    author['updated'] = datetime.now(timezone.utc).isoformat()
    author['publications'] = {p['author_pub_id']: p for p in publications}
    return author


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', type=Path,
                        default=Path(__file__).resolve().parent / 'results')
    args = parser.parse_args()
    scholar_id = os.environ.get('GOOGLE_SCHOLAR_ID', '').strip()
    if not scholar_id:
        raise ValueError('GOOGLE_SCHOLAR_ID must be configured')
    # Validate before writing, so a failed crawl cannot replace the last good data.
    author = prepare_author(fetch_author(scholar_id), scholar_id)
    shieldsio_data = {
        'schemaVersion': 1,
        'label': 'citations',
        'message': str(author['citedby']),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename, data in [('gs_data.json', author),
                           ('gs_data_shieldsio.json', shieldsio_data)]:
        with (args.output_dir / filename).open('w', encoding='utf-8') as outfile:
            json.dump(data, outfile, ensure_ascii=False)
    print(f"Updated {author['name']}: {author['citedby']} citations, "
          f"{len(author['publications'])} publications ({author['updated']})")


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    try:
        main()
    except Exception as error:
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            message = f'{type(error).__name__}: {error}'
            message = message.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
            print(f'::error::{message}', flush=True)
        raise
