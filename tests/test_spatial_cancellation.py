import numpy as np
import pytest

from echodzpro import migration, spatial
from echodzpro.processing import Stack
from echodzpro.readers.io import Cancelled
from test_viewer import profile


def cancel():
    raise Cancelled('cancelled in calculation')


def test_spatial_grid_passes_check_to_stack_evaluation(monkeypatch):
    p = profile(shape=(24, 30))
    stack = Stack().add(spatial.MEAN, (4,))
    calls = []

    def evaluate(self, *args, **kwargs):
        calls.append(kwargs.get('check'))
        kwargs['check']()

    # Permit the outer block check, then cancel specifically inside evaluate.
    count = 0
    def check():
        nonlocal count
        count += 1
        if count > 1:
            cancel()

    monkeypatch.setattr(Stack, 'evaluate', evaluate)
    with pytest.raises(Cancelled):
        spatial.grid(stack, p, np.arange(24), np.arange(30), check=check)
    assert calls == [check]


@pytest.mark.parametrize('post,out', [(False, False), (False, True), (True, False)])
def test_spatial_grid_passes_check_to_migration(monkeypatch, post, out):
    p = profile(shape=(24, 30))
    stack = Stack().add(migration.KIRCHHOFF, (1500, 3, 2, 0, 0, 45, 1, .5))
    if post:
        stack = stack.add(spatial.MEAN, (4,))
    calls = []

    def migrated(*args, **kwargs):
        calls.append(kwargs.get('check'))
        raise Cancelled('inside migration')

    monkeypatch.setattr(migration, 'migrated_grid', migrated)
    target = np.empty((24, 30)) if out else None
    def check():
        pass
    with pytest.raises(Cancelled):
        spatial.grid(stack, p, np.arange(24), np.arange(30), out=target, check=check)
    assert calls == [check]


def test_migration_checks_cancellation_during_numerical_kernel(monkeypatch):
    p = profile(shape=(24, 30))
    stack = Stack().add(migration.KIRCHHOFF, (1500, 3, 2, 0, 0, 45, 1, .5))
    in_kernel = False

    def kernel(data, *args, **kwargs):
        nonlocal in_kernel
        in_kernel = True
        assert kwargs['progress'] is not None
        kwargs['progress'](.5)
        pytest.fail('cancellation was ignored inside migration')

    def check():
        if in_kernel:
            cancel()

    monkeypatch.setattr(migration, 'migrate', kernel)
    with pytest.raises(Cancelled):
        migration.migrated_grid(stack, 0, p, np.arange(24), np.arange(30), check=check)
    assert in_kernel


def test_real_migration_kernel_cancels_after_progress():
    p = profile(shape=(96, 262))
    stack = Stack().add(migration.KIRCHHOFF, (1500, 3, 2, 0, 0, 45, 1, .5))
    reported = []

    def progress(value):
        reported.append(value)

    def check():
        if reported:
            cancel()

    before = p.amplitudes.copy()
    with pytest.raises(Cancelled):
        migration.migrated_grid(stack, 0, p, np.arange(96), np.arange(262),
                                progress=progress, check=check)
    assert reported
    np.testing.assert_array_equal(p.amplitudes, before)
