import faulthandler
import pytest
from _pytest.faulthandler import fault_handler_stderr_fd_key

@pytest.hookimpl(trylast=True)
def pytest_configure(config):
    faulthandler.enable(file=config.stash[fault_handler_stderr_fd_key], all_threads=False)
