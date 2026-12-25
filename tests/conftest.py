"""The fixture that several test modules share, beside core's plugin."""

from collections.abc import Iterator

import pytest
from xippios.core.testing import ReplayFixture

from xippios.faostat._client import auth

# Core's plugin keeps the default run offline (sdk-core ADR-0035), runs anyio tests on
# asyncio and serves the family check in tests/test_family.py.
pytest_plugins = ["xippios.core.testing.plugin"]


@pytest.fixture
def logged_in(replay_fixture: ReplayFixture) -> Iterator[None]:
    """The test logs in through the recorded login, the process's token forgotten around it.

    A module whose tests all need it says so once, with
    ``pytestmark = pytest.mark.usefixtures("logged_in")``. It is not autouse, since
    ``tests/test_client.py`` mounts the logins it tests itself and a live test logs in for
    real.
    """
    auth.reset()
    replay_fixture("auth_login", "login")
    yield
    auth.reset()
