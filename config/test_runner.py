from django.test.runner import DiscoverRunner

from .celery import app as celery_app


class DeskFlowTestRunner(DiscoverRunner):
    """
    Runs Celery tasks in the test process instead of sending them to Redis.

    Without this, tests that commit transactions would publish real tasks to
    the broker, where a running worker could act on them against the
    development database. Django already swaps in its in-memory email backend
    for tests in the same way.
    """

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self._previous_always_eager = celery_app.conf.task_always_eager
        celery_app.conf.task_always_eager = True

    def teardown_test_environment(self, **kwargs):
        celery_app.conf.task_always_eager = self._previous_always_eager
        super().teardown_test_environment(**kwargs)
