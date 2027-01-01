from types import SimpleNamespace

from app import config
from app.cloudwatch import publish_metrics
from app.parameter_store import load_secret_overrides
from app.storage import LocalLogStorage, S3LogStorage


class FakeBody:
    def __init__(self, value):
        self.value = value
        self.closed = False

    def read(self):
        return self.value

    def close(self):
        self.closed = True


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        self.objects[kwargs['Key']] = kwargs['Body']

    def get_object(self, **kwargs):
        return {'Body': FakeBody(self.objects[kwargs['Key']])}


def test_s3_storage_keeps_raw_log_only_and_cleans_local_copy(tmp_path):
    local = LocalLogStorage(tmp_path)
    s3 = FakeS3()
    storage = S3LogStorage('project-k-test-bucket', 'ap-southeast-2', s3, local)
    failure_id = 'a1a1a1a1-a1a1-a1a1-a1a1-a1a1a1a1a1a1'
    assert storage.save_log(failure_id, 'safe raw text') == f'raw-logs/{failure_id}.log'
    assert not (tmp_path / f'{failure_id}.log').exists()
    assert storage.get_log(failure_id) == 'safe raw text'
    assert list(s3.objects) == [f'raw-logs/{failure_id}.log']


def test_s3_user_scopes_are_separate_under_existing_raw_logs_prefix():
    s3 = FakeS3()
    storage = S3LogStorage('project-k-test-bucket', 'ap-southeast-2', s3)
    failure_id = 'c3c3c3c3-c3c3-c3c3-c3c3-c3c3c3c3c3c3'
    storage.save_log(failure_id, 'alice private log', user_id='alice')
    storage.save_log(failure_id, 'bob private log', user_id='bob')
    assert storage.get_log(failure_id, user_id='alice') == 'alice private log'
    assert storage.get_log(failure_id, user_id='bob') == 'bob private log'
    assert set(s3.objects) == {
        f'raw-logs/users/alice/{failure_id}.log',
        f'raw-logs/users/bob/{failure_id}.log',
    }


def test_s3_failure_falls_back_to_private_local_storage(tmp_path):
    class BrokenS3:
        def put_object(self, **kwargs):
            raise RuntimeError('network unavailable')

    local = LocalLogStorage(tmp_path)
    storage = S3LogStorage('project-k-test-bucket', 'ap-southeast-2', BrokenS3(), local)
    failure_id = 'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2'
    assert storage.save_log(failure_id, 'fallback text') == f'{failure_id}.log'
    assert storage.get_log(failure_id) == 'fallback text'


def test_cloudwatch_publishes_only_named_metrics(monkeypatch):
    monkeypatch.setattr(config, 'AWS_CLOUDWATCH_ENABLED', True)
    calls = []
    client = SimpleNamespace(put_metric_data=lambda **kwargs: calls.append(kwargs))
    assert publish_metrics([{'name': 'RequestErrors', 'value': 1}, {'name': 'bad metric', 'value': 2}], client)
    assert calls[0]['MetricData'][0]['MetricName'] == 'RequestErrors'


def test_parameter_store_reads_only_allowlisted_values():
    requested = []

    def get_parameter(**kwargs):
        requested.append(kwargs['Name'])
        return {'Parameter': {'Value': 'value'}}

    values = load_secret_overrides('ap-southeast-2', '/project-k/production', SimpleNamespace(get_parameter=get_parameter))
    assert set(values) == {'GEMINI_API_KEY', 'GROQ_API_KEY', 'PROJECT_K_INGEST_TOKEN', 'PROJECT_K_USER_TOKENS_JSON'}
    assert all(name.startswith('/project-k/production/') for name in requested)
