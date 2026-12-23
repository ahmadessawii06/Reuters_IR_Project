"""Enrich Reuters articles and load them into Elasticsearch."""
import argparse
import json
from collections import Counter
from pathlib import Path
from itertools import islice

from .config import ROOT, OUT, INDEX, MODEL, NLP_MODEL, client
from .parser import iter_articles
from .geo import Gazetteer
from .temporal import extract


# Split documents into smaller batches.
def chunks(items, n):
    batch = []
    for item in items:
        batch.append(item)
        if len(batch) == n:
            yield batch
            batch = []
    if batch:
        yield batch


# Add dates, places and vectors before indexing.
def enrich(source, dest, limit=None):
    import spacy
    from sentence_transformers import SentenceTransformer

    nlp = spacy.load(NLP_MODEL, disable=['parser', 'lemmatizer', 'tagger', 'attribute_ruler']) #use only NER
    model = SentenceTransformer(MODEL)
    geo = Gazetteer(OUT / 'geo_cache.json')

    docs = iter_articles(source)#read the articles from the source file using the iter_articles function
    if limit:
        docs = islice(docs, limit)

    count = 0
    stats = Counter()
    tmp = dest.with_suffix('.tmp')

    with tmp.open('w', encoding='utf-8') as f:
        for batch in chunks(docs, 128):
            texts = []
            for doc in batch:
                texts.append(doc['title'] + '\n' + doc['content']) #here we concatenate title and content for vectorization

            vectors = model.encode(texts, batch_size=32, normalize_embeddings=True,#each text is converted into a vector representation using the SentenceTransformer model
                                   show_progress_bar=False)
            nlp_docs = nlp.pipe(texts, batch_size=32)

            for doc, text, nlp_doc, vector in zip(batch, texts, nlp_docs, vectors):

                
                # Extract dates and geographic mentions.
                doc['temporal_expressions'] = extract(text, nlp_doc.ents, doc['date'])
                refs = geo.extract(nlp_doc.ents)
                body_entities = []
                for entity in nlp_doc.ents:
                    if entity.start_char > len(doc['title']):
                        body_entities.append(entity)
                body_refs = geo.extract(body_entities)

                doc['georeferences'] = refs
                location, location_source = geo.representative(doc, refs, body_refs)
                doc['geopoint'] = location
                doc['geopoint_source'] = location_source
                doc['content_vector'] = vector.tolist()

                stats[location_source] += 1
                stats['temporal_mentions'] += len(doc['temporal_expressions'])
                stats['geo_mentions'] += len(refs)
                f.write(json.dumps(doc, ensure_ascii=False) + '\n')
                count += 1

            if count % 1024 == 0:
                print('Enriched', count, flush=True)
                geo.flush()

    geo.flush()
    tmp.replace(dest)
    stats['documents'] = count
    (OUT / 'enrichment_stats.json').write_text(json.dumps(stats, indent=2), encoding='utf-8')


# Read enriched documents one at a time.
def read_jsonl(path):
    with Path(path).open(encoding='utf-8') as f:
        for line in f:
            yield json.loads(line)


# Check the input before deleting the existing index.
def validate_enriched(path, expected_count):
    from .config import DIM

    ids = set()
    for doc in read_jsonl(path):
        id_ = doc.get('id')
        if not id_ or id_ in ids:
            raise ValueError(f'Missing or duplicate article ID: {id_}')
        if len(doc.get('content_vector') or []) != DIM:
            raise ValueError(f'Invalid vector size for article {id_}')
        ids.add(id_)

    if len(ids) != expected_count:
        raise ValueError(f'Expected {expected_count} articles, found {len(ids)}')


# Create a fresh index and upload documents in bulk.
def rebuild(path, expected_count=21578):
    from elasticsearch.helpers import streaming_bulk

    validate_enriched(path, expected_count)
    es = client()
    mapping = json.loads((ROOT / 'mapping.json').read_text(encoding='utf-8'))
    es.indices.delete(index=INDEX, ignore_unavailable=True)
    es.indices.create(index=INDEX, **mapping)

    def actions():#set up the actions for bulk indexing
        for doc in read_jsonl(path):
            yield {'_index': INDEX, '_id': doc['id'], '_source': doc}

    ok = 0
    failed = 0
    with (OUT / 'index_failures.jsonl').open('w', encoding='utf-8') as failures:
        for success, item in streaming_bulk(
            es, actions(), chunk_size=500, max_chunk_bytes=30 * 1024 * 1024,
            raise_on_error=False, raise_on_exception=False, max_retries=3
        ):
            if success:
                ok += 1
            else:
                failed += 1
                failures.write(json.dumps(item) + '\n')

    es.indices.refresh(index=INDEX)
    count = es.count(index=INDEX)['count']
    print(f'Indexed={ok}, failed={failed}, count={count}')
    stats = {'indexed': ok, 'failed': failed, 'count': count}
    (OUT / 'index_stats.json').write_text(json.dumps(stats, indent=2), encoding='utf-8')

    # Save example analyzer results for the report.
    examples = [
        ('reuters_content', 'Showers continued throughout the week in <b>Bahia</b>'),
        ('autocomplete_index', 'COCOA REVIEW')
    ]
    results = {}
    for analyzer, text in examples:
        tokens = es.indices.analyze(index=INDEX, analyzer=analyzer, text=text)['tokens']
        results[analyzer] = [token['token'] for token in tokens]
    (OUT / 'analyze.json').write_text(json.dumps(results, indent=2), encoding='utf-8')

    if failed or count != ok:
        raise SystemExit('Index incomplete; inspect outputs/index_failures.jsonl')


# Read command-line options and start the requested steps.
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=str(ROOT / 'data/data-project-IR.zip'))
    parser.add_argument('--limit', type=int)
    parser.add_argument('--reuse-enriched', action='store_true')
    parser.add_argument('--enrich-only', action='store_true')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)

    if args.limit:
        path = OUT / 'enriched_smoke.jsonl'
    else:
        path = OUT / 'enriched.jsonl'

    if not args.reuse_enriched:
        enrich(args.source, path, args.limit)
    if not args.enrich_only:
        rebuild(path, min(args.limit, 21578) if args.limit else 21578)


if __name__ == '__main__':
    main()
