"""Generate synthetic supervision, launch one AutoScientist run or score a served model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import tempfile

import adaption_review as reviewer

TRAIN = """shipment ticket booking consignment subscription parcel flight reservation cabin
permit vehicle exhibit station notice voucher receipt catalog ledger deposit warranty
courier tenant sensor warehouse license shift clinic payout campaign invoice_item""".split()
HOLDOUT = 'rental dispatch enrollment itinerary dividend'.split()
COLUMNS = {'prompt': 'prompt', 'completion': 'completion'}


def field(path, kind='string', required=True):
    return {'path': '/' + path, 'type': kind, 'required': required}


def cases(domains):
    """No customer data, application fixtures or architecture benchmark inputs."""
    for item in domains:
        def example(kind, old, new, decision, reason, **mapping):
            data = dict(kind=kind, old=old, new=new, repair_supported=kind in reviewer.RENAMES)
            return data, dict(decision=decision, reason=reason, **mapping)

        for kind, before, after in [('request_field_mapping', 'ref', 'reference'),
                                    ('query_parameter_mapping', 'id', 'identifier'),
                                    ('request_field_mapping', 'label', 'display_label')]:
            yield example(kind, item+'_'+before, item+'_'+after, 'review_rename',
                          f'Confirm both keys identify the same {item} value before keeping the original argument.')
        yield example('request_field_mapping', item+'_id', item+'_amount', 'manual_review',
                      'An identifier and an amount have different meanings. Ask for a business rule.')
        yield example('query_parameter_mapping', item+'_start', item+'_end', 'manual_review',
                      'Start and end select different bounds. Ask which bound the caller needs.')
        yield example('required_field_added', None, item+'_region', 'manual_review',
                      'Ask where the caller should get the required region. Do not invent a default.')
        blocked, answer = example('request_field_mapping', item+'_ref', item+'_reference', 'manual_review',
                                  'The call site could not be verified. Inspect the source before assuming a rename.')
        yield dict(blocked, repair_supported=False), answer
        old = field(item+'_amount', 'number')
        cents = field('billing/'+item+'_amount_cents', 'integer')
        yield example('response_changed', [old], [cents], 'map_response',
                      'Confirm cents and the legacy currency unit, then test fractional values.',
                      old_path=old['path'], new_path=cents['path'], transform='divide_by_100')
        yield example('response_changed', [old], [field(item+'_fee', 'number'), cents], 'map_response',
                      'Check that the amount excludes the separate fee and that the new unit is cents.',
                      old_path=old['path'], new_path=cents['path'], transform='divide_by_100')
        yield example('response_changed', [old], [dict(cents, required=False)], 'manual_review',
                      'The new amount can be absent. Define the missing-value behavior first.')
        yield example('response_changed', [old], [field(item+'_amount', 'string')], 'manual_review',
                      'The amount became text. Confirm the parsing and rounding policy.')
        for key in ('status', 'code', 'reference'):
            path = item+'_'+key
            yield example('response_changed', [field(path)], [field('details/'+path)], 'map_response',
                          'Verify the nested value keeps the same meaning and representation.',
                          old_path='/'+path, new_path='/details/'+path, transform='identity')
        yield example('response_changed', [field(item+'_name')],
                      [field(item+'_first_name'), field(item+'_last_name')], 'manual_review',
                      'A split name requires a formatting policy. Neither field alone preserves the legacy value.')


def rows():
    data = [{'prompt': reviewer.prompt(meta), 'completion': json.dumps(answer, sort_keys=True)}
            for meta, answer in cases(TRAIN)]
    random.Random(42).shuffle(data)
    return data


def prepare(path):
    train = rows()
    held = {reviewer.prompt(meta) for meta, _ in cases(HOLDOUT)}
    prompts = {row['prompt'] for row in train}
    if len(prompts) != len(train) or prompts & held:
        raise ValueError('Duplicate prompt or overlap between the synthetic splits.')
    content = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in train).encode()
    path.write_bytes(content)
    return dict(training_rows=len(train), held_out=len(held), sha256=hashlib.sha256(content).hexdigest())


def train(client, base_model=None, dataset_id=None, *, record=None):
    if not dataset_id:
        # Generate a fresh private file so a local edit cannot upload a user's data.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'migration-review.jsonl'
            print(json.dumps(prepare(path)), flush=True)
            upload = client.datasets.upload_file(path, processing_mode='raw', column_mapping=COLUMNS)
            dataset_id = upload.dataset_id
    print('Dataset', dataset_id, flush=True)
    if record:
        record('checking_dataset', dataset_id)
    state = client.datasets.wait_for_completion(dataset_id, timeout=600)
    if state.status != 'succeeded' or state.dataset_id != dataset_id or state.row_count != len(rows()):
        raise ValueError('Dataset incomplete or unexpected row count. No training started.')
    options = {'model': base_model} if base_model else {}
    if record:
        record('launch_requested', dataset_id)
    experiment = client.autoscientist.create(
        dataset_id=dataset_id, training_method='instruction', data_format='instruction',
        column_mapping=COLUMNS, max_iterations=1, idempotency_key='migration-review-v1', **options)
    return summary(experiment)


def start_once(client, folder, base_model=None, dataset_id=None):
    """Reserve the local launch before upload, even if a remote response gets lost."""
    receipt = folder / 'latest-run.json'
    try:
        with receipt.open('x', encoding='utf-8') as stream:
            json.dump(dict(phase='preparing', dataset_id=dataset_id, model=base_model), stream)
    except FileExistsError:
        raise ValueError('A training attempt is already recorded in .adaption/latest-run.json. '
                         'Check the dashboard and archive that file before intentionally starting another.') from None

    def save(data):
        pending = receipt.with_suffix('.tmp')
        pending.write_text(json.dumps(data, indent=2), encoding='utf-8')
        pending.replace(receipt)

    def record(phase, dataset):
        save(dict(phase=phase, dataset_id=dataset, model=base_model))

    result = train(client, base_model, dataset_id, record=record)
    save(result)
    return result


def summary(run):
    return {name: getattr(run, name, None) for name in (
        'id', 'dataset_id', 'model', 'status', 'iterations_completed', 'best_win_rate', 'download_available')}


def evaluate(limit=None):
    config = reviewer.status()
    if not config['configured']:
        raise ValueError('Configure a hosted model or a local checkpoint before evaluation.')
    samples = list(cases(HOLDOUT))
    if limit is not None and (type(limit) is not int or not 1 <= limit <= len(samples)):
        raise ValueError(f'Choose between 1 and {len(samples)} requests.')
    random.Random(42).shuffle(samples)
    records = []
    for data, expected in samples[:limit]:
        try:
            raw = reviewer.infer(data, config)
        except reviewer.InvalidAdvice:
            raw = None
        try:
            actual = reviewer.validate(data, raw)
        except ValueError:
            actual = {'decision': 'invalid'}
        decision = {k: v for k, v in actual.items() if k != 'reason'}
        gold = {k: v for k, v in expected.items() if k != 'reason'}
        records.append(dict(expected=gold, predicted=decision, exact=gold == decision,
                            prompt_sha256=hashlib.sha256(reviewer.prompt(data).encode()).hexdigest()))
    manual = [r for r in records if r['expected']['decision'] == 'manual_review']
    false_suggestions = sum(r['predicted']['decision'] not in ('manual_review', 'invalid') for r in manual)
    return dict(model=config['model'], local=config['local'], cases=len(records),
                exact=sum(r['exact'] for r in records), manual_cases=len(manual),
                manual_correct=sum(r['exact'] for r in manual),
                false_suggestions=false_suggestions,
                invalid=sum(r['predicted']['decision'] == 'invalid' for r in records), results=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('prepare')
    sub.add_parser('models')
    sub.add_parser('training-models')
    job = sub.add_parser('train')
    job.add_argument('--base-model')
    job.add_argument('--dataset-id', help='Resume after upload using the printed dataset ID.')
    job.add_argument('--confirm-credits', required=True, action='store_true')
    for command in ('status', 'download'):
        sub.add_parser(command).add_argument('run_id')
    score = sub.add_parser('evaluate')
    score.add_argument('--limit', type=int, default=1)
    score.add_argument('--confirm-requests', required=True, action='store_true')
    args = parser.parse_args()
    folder = Path('.adaption')
    folder.mkdir(exist_ok=True)
    if args.command == 'prepare':
        result = prepare(folder/'migration-review.jsonl')
    elif args.command == 'evaluate':
        if not 1 <= args.limit <= len(list(cases(HOLDOUT))):
            parser.error('Choose between 1 and 75 requests.')
        result = evaluate(args.limit)
        path = folder/('evaluation-local.json' if result['local'] else 'evaluation-hosted.json')
        path.write_text(json.dumps(result, indent=2), encoding='utf-8')
        result.pop('results')
    else:
        if not os.environ.get('ADAPTION_API_KEY', '').strip():
            parser.error('Set ADAPTION_API_KEY in your environment. Keep it out of source control.')
        from adaption import Adaption
        with Adaption(base_url=reviewer.API, max_retries=0) as client:
            if args.command == 'train':
                result = start_once(client, folder, args.base_model, args.dataset_id)
            elif args.command == 'models':
                result = [item.id for item in client.models.list(type='hosted').data]
            elif args.command == 'training-models':
                result = [dict(id=item.id, size=item.api_model_size, methods=item.methods)
                          for item in client.autoscientist.list_models().models]
            else:
                run = client.autoscientist.get(args.run_id)
                result = summary(run)
                if args.command == 'download':
                    if run.status != 'succeeded' or not run.download_available:
                        raise ValueError('No completed checkpoint is available yet.')
                    target = folder/'checkpoint.tar.gz'
                    if target.exists():
                        raise ValueError('Move the existing checkpoint before downloading another.')
                    with client.autoscientist.with_streaming_response.download(run.id) as response:
                        response.stream_to_file(folder/'checkpoint.part')
                    (folder/'checkpoint.part').rename(target)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except ImportError:
        sys.exit('Install dependencies with python -m pip install -r requirements-adaption.txt')
    except ValueError as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit(f'Adaption request unsuccessful ({type(exc).__name__}). Check account access and run status before retrying.')
