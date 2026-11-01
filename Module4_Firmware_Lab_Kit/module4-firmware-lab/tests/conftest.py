import pytest

from host.sensor_link import SensorLink
from sim.sim_device import start_server


@pytest.fixture()
def sim_url():
    """Start a fresh simulated board for one test and give its address."""
    server = start_server(port=0)
    port = server.server_address[1]
    yield f"socket://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


@pytest.fixture()
def link(sim_url):
    """A SensorLink already connected to the simulated board (normal mode)."""
    with SensorLink(sim_url, timeout=0.5) as conn:
        yield conn
