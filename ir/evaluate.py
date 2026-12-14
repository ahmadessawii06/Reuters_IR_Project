"""Evaluate extraction and retrieval using real relevance judgments."""
import argparse
import csv
import json
import math
import random
from pathlib import Path

from .config import OUT, WEIGHTS
from .indexer import read_jsonl
from .geo import Gazetteer, norm
from .search import search, autocomplete, top_places, histogram, active_weights

# Test queries are separate from the queries used to tune the weights.
TEST = [
    ('Q1', 'cocoa harvest', 'February 1987', 'Brazil'),
    ('Q2', 'oil prices OPEC', 'last week of March 1987', 'Persian Gulf'),
    ('Q3', 'interest rates', '', 'Tokyo'),
    ('Q4', 'grain exports', 'April 1987', ''),
    ('Q5', '', '15 June 1987', 'London'),
    ('Q6', 'dollar exchange rate', 'May 1987', 'Japan'),
    ('Q7', 'wheat exports', 'June 1987', 'Canada'),
    ('Q8', 'coffee exports', 'March 1987', 'Brazil'),
    ('Q9', 'trade deficit', 'April 1987', 'United States'),
    ('Q10', 'gold prices', 'July 1987', 'London'),
    ('Q11', 'sugar production', 'May 1987', 'India'),
    ('Q12', 'bank lending', 'June 1987', 'Germany'),
    ('Q13', 'oil production', 'September 1987', 'Saudi Arabia'),
    ('Q14', 'soybean harvest', 'March 1987', 'Argentina'),
    ('Q15', 'stock market', 'October 1987', 'New York'),
]
TRAIN = [
    ('T1', 'cotton exports', 'April 1987', 'Egypt'),
    ('T2', 'currency exchange', 'March 1987', 'Switzerland'),
    ('T3', 'copper prices', 'June 1987', 'Chile'),
]

# Try different weights and decay scales on the training queries.
CANDIDATES = [
    WEIGHTS.copy(),
    dict(lexical=.5, semantic=.2, temporal=.15, spatial=.15),
    dict(lexical=.25, semantic=.25, temporal=.25, spatial=.25),
    dict(lexical=.3, semantic=.4, temporal=.15, spatial=.15),
    dict(lexical=.35, semantic=.25, temporal=.25, spatial=.15),
    dict(WEIGHTS, days=14.0, km=750.0),
    dict(WEIGHTS, days=3.0, km=250.0),
]


def save(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


# Calculate precision, recall and F1.
def prf(tp, fp, fn):
    precision = 0.0
    recall = 0.0
    f1 = 0.0
    if tp + fp > 0:
        precision = tp / (tp + fp)
    if tp + fn > 0:
        recall = tp / (tp + fn)
    if precision + recall > 0:
        f1 = 2 * precision * recall / (precision + recall)
    return {'precision': precision, 'recall': recall, 'f1': f1,
            'tp': tp, 'fp': fp, 'fn': fn}


# Give higher importance to relevant documents at the top of the list.
def dcg(grades):
    result = 0.0
    for rank, grade in enumerate(grades, 1):
        result += (2 ** grade - 1) / math.log2(rank + 1)
    return result


# Grades 1 and 2 are relevant for binary metrics; nDCG uses all three grades.
def rank_metrics(ids, grades):
    total_relevant = 0
    for grade in grades.values():
        if grade > 0:
            total_relevant += 1

    relevant_found = 0
    precision_sum = 0.0
    top10_grades = []
    for rank, doc_id in enumerate(ids[:20], 1):
        grade = grades.get(doc_id, 0)
        if grade > 0:
            relevant_found += 1
            precision_sum += relevant_found / rank
        if rank <= 10:
            top10_grades.append(grade)

    relevant_at_10 = 0
    for grade in top10_grades:
        if grade > 0:
            relevant_at_10 += 1

    ap = 0.0
    if total_relevant > 0:
        ap = precision_sum / total_relevant

    ideal = dcg(sorted(grades.values(), reverse=True)[:10])
    ndcg = 0.0
    if ideal > 0:
        ndcg = dcg(top10_grades) / ideal

    return {'precision@10': relevant_at_10 / 10,
            'ap@20_pooled': ap, 'ndcg@10': ndcg}


# Prepare geographic evaluation and the manual temporal annotation sample.
def extraction_prepare():
    docs = []
    for doc in read_jsonl(OUT / 'enriched.jsonl'):
        doc.pop('content_vector', None)
        docs.append(doc)

    rng = random.Random(42)
    sample = rng.sample(docs, 500)
    geo = Gazetteer()
    tp = fp = fn = 0
    unmapped = set()
    rows = []

    for doc in sample:
        gold = set()
        missing = []
        for label in doc['places']:
            code = geo.country_code(label)
            if code:
                gold.add(code)
            else:
                missing.append(label)
                unmapped.add(label)
                gold.add('UNMAPPED:' + label)

        predicted = set()
        for ref in doc['georeferences']:
            if ref['country']:
                predicted.add(ref['country'])

        doc_tp = len(gold & predicted)
        doc_fp = len(predicted - gold)
        doc_fn = len(gold - predicted)
        tp += doc_tp
        fp += doc_fp
        fn += doc_fn
        rows.append({'id': doc['id'], 'gold': sorted(gold),
                     'predicted': sorted(predicted), 'unmapped': missing,
                     'tp': doc_tp, 'fp': doc_fp, 'fn': doc_fn})

    save(OUT / 'geo_sample.json', rows)
    metrics = prf(tp, fp, fn)
    metrics.update({'sample_size': 500, 'seed': 42, 'unmapped_labels': sorted(unmapped)})
    save(OUT / 'geo_metrics.json', metrics)

    target = OUT / 'temporal_gold.json'
    # Keep existing manual work if the command is run again.
    if target.exists():
        by_id = {doc['id']: doc for doc in docs}
        temporal = [by_id[row['id']] for row in load(target)]
    else:
        temporal = rng.sample(docs, 50)
        gold_rows = []
        for doc in temporal:
            gold_rows.append({'id': doc['id'], 'date': doc['date'],
                              'title': doc['title'], 'content': doc['content'],
                              'gold': None})
        save(target, gold_rows)

    predictions = {}
    for doc in temporal:
        predictions[doc['id']] = doc['temporal_expressions']
    save(OUT / 'temporal_predictions.json', predictions)
    print('Geo metrics saved; complete temporal_gold.json (gold=[] if no expressions).')


def temporal_items(expressions, normalized):
    items = set()
    for expression in expressions:
        text = norm(expression['text'])
        if normalized:
            value = expression['value']
            end = expression.get('end', value)
            items.add((text, value, end))
        else:
            items.add(text)
    return items


# Compare manually annotated dates with the extractor output.
def temporal_score():
    rows = load(OUT / 'temporal_gold.json')
    predictions = load(OUT / 'temporal_predictions.json')
    if len(rows) != 50 or any(not isinstance(row['gold'], list) for row in rows):
        raise SystemExit('Complete all 50 manual annotations first')

    metrics = {'sample_size': 50}
    for name, normalized in [('detection', False), ('normalized', True)]:
        tp = fp = fn = 0
        for row in rows:
            gold = temporal_items(row['gold'], normalized)
            predicted = temporal_items(predictions[row['id']], normalized)
            tp += len(gold & predicted)
            fp += len(predicted - gold)
            fn += len(gold - predicted)
        metrics[name] = prf(tp, fp, fn)
    save(OUT / 'temporal_metrics.json', metrics)


# Collect the top 20 documents from each ranking variant for human judgment.
def pool(stage):
    variants = {}
    if stage == 'train':
        queries = TRAIN
        for i, weights in enumerate(CANDIDATES):
            variants[f'W{i}'] = ('D', weights)
    else:
        queries = TEST
        weights = active_weights()
        for variant in 'ABCD':
            variants[variant] = (variant, weights)

    runs = {}
    articles = {}
    fields = ['id', 'title', 'date', 'content', 'dateline', 'geopoint',
              'geopoint_source', 'georeferences', 'temporal_expressions']
    for query_id, text, date, place in queries:
        runs[query_id] = {}
        articles[query_id] = {}
        for name, (variant, weights) in variants.items():
            hits = search(text, date, place, variant=variant, size=20, weights=weights)['hits']
            runs[query_id][name] = []
            for hit in hits:
                doc_id = hit['id']
                runs[query_id][name].append(doc_id)
                articles[query_id][doc_id] = {key: hit.get(key) for key in fields}
        print(query_id, 'pool:', len(articles[query_id]), flush=True)

    save(OUT / f'{stage}_runs.json', runs)
    save(OUT / f'{stage}_pool_articles.json', articles)
    target = OUT / f'{stage}_judgments.csv'

    # Preserve previous grades when regenerating a pool.
    old = {}
    if target.exists():
        with target.open(encoding='utf-8', newline='') as f:
            for row in csv.DictReader(f):
                old[(row['query_id'], row['doc_id'])] = row['grade']

    with target.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['query_id', 'query_text', 'query_time', 'query_place',
                         'doc_id', 'title', 'date', 'grade'])
        for query_id, text, date, place in queries:
            for doc_id, hit in sorted(articles[query_id].items()):
                grade = old.get((query_id, doc_id), '')
                writer.writerow([query_id, text, date, place, doc_id,
                                 hit['title'], hit['date'], grade])
    print('Fill grades 0, 1, 2 using full articles in', stage + '_pool_articles.json')


# Do not calculate scores until all pooled documents have been judged.
def read_grades(stage, runs):
    grades = {query_id: {} for query_id in runs}
    with (OUT / f'{stage}_judgments.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            if row['grade'] not in ('0', '1', '2'):
                raise SystemExit('Missing/invalid human judgment: ' + row['query_id'] + '/' + row['doc_id'])
            grades[row['query_id']][row['doc_id']] = int(row['grade'])

    for query_id, variants in runs.items():
        for ids in variants.values():
            for doc_id in ids:
                if doc_id not in grades[query_id]:
                    raise SystemExit('Judgments do not cover the entire pool')
    return grades


# Calculate metrics per query and average them for each system.
def score(stage):
    runs = load(OUT / f'{stage}_runs.json')
    grades = read_grades(stage, runs)
    per_query = {}
    for query_id, variants in runs.items():
        per_query[query_id] = {}
        for variant, ids in variants.items():
            per_query[query_id][variant] = rank_metrics(ids, grades[query_id])

    first_query = next(iter(per_query.values()))
    averages = {}
    for variant in first_query:
        averages[variant] = {}
        for metric in first_query[variant]:
            total = 0.0
            for results in per_query.values():
                total += results[variant][metric]
            averages[variant][metric] = total / len(per_query)
        averages[variant]['map@20_pooled'] = averages[variant].pop('ap@20_pooled')

    save(OUT / f'{stage}_metrics.json', {
        'averages': averages, 'per_query': per_query,
        'note': 'MAP uses pooled judgments and top-20 runs; binary relevant = grade >= 1.'})

    if stage == 'train':
        winner = max(averages, key=lambda variant: averages[variant]['ndcg@10'])
        weights = CANDIDATES[int(winner[1:])]
        save(OUT / 'chosen_weights.json', weights)
        print('Selected', winner, weights)
    print(json.dumps(averages, indent=2))


# Save examples of the four services for the report.
def demo():
    result = {'autocomplete': {}, 'queries': {}}
    for query in ['co', 'coc', 'cocao', 'opec oil']:
        result['autocomplete'][query] = autocomplete(query)
    for query_id, text, date, place in TEST[:5]:
        result['queries'][query_id] = {}
        for variant in 'ABCD':
            result['queries'][query_id][variant] = search(text, date, place, variant=variant, size=10)
    result['places'] = top_places()
    result['timeline'] = histogram()
    result['filtered_timeline'] = histogram('crude oil', '', 'Persian Gulf')
    save(OUT / 'demo_results.json', result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['extract-prepare', 'temporal-score',
                        'train-pool', 'train-score', 'test-pool', 'test-score', 'demo'])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.action == 'extract-prepare':
        extraction_prepare()
    elif args.action == 'temporal-score':
        temporal_score()
    elif args.action == 'train-pool':
        pool('train')
    elif args.action == 'train-score':
        score('train')
    elif args.action == 'test-pool':
        pool('test')
    elif args.action == 'test-score':
        score('test')
    elif args.action == 'demo':
        demo()


if __name__ == '__main__':
    main()
