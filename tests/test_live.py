"""Against a running server: ROINT_BASE_URL=http://localhost:3000/v1 pytest -m live"""

import os

import pytest

from roint import Client, verify_upload

BASE = os.environ.get("ROINT_BASE_URL")
pytestmark = [pytest.mark.live, pytest.mark.skipif(not BASE, reason="set ROINT_BASE_URL")]


@pytest.fixture(scope="module")
def client():
    return Client(base_url=BASE, api_key=os.environ.get("ROINT_API_KEY"))


def test_network_nodes_and_readings(client):
    assert client.network()["nodes"] >= 1
    real = list(client.nodes(origin="real"))
    assert real and not any(node["simulated"] for node in real)
    readings = list(client.readings(real[0]["id"]))
    assert all(reading["sensor"] in ("MQ-135", "MQ-3") for reading in readings)


def test_a_sealed_upload_verifies_to_peaq(client):
    # Uploads in a published day were sealed long ago: take one from the dataset itself.
    days = client.datasets()
    if not days:
        pytest.skip("no dataset yet")
    rows = client.download_dataset(days[-1]["day"]).decode().splitlines()[1:]
    upload = client.upload(rows[0].split(",")[-1])
    assert upload["proof"] and upload["proof"]["txHash"]
    assert verify_upload(upload)


def test_dataset_download_matches_its_onchain_hash(client):
    days = client.datasets()
    if not days:
        pytest.skip("no dataset yet")
    content = client.download_dataset(days[-1]["day"])  # verify=True raises on mismatch
    assert content.startswith(b"timestamp_utc,")
    card = client.dataset_card(days[-1]["day"])
    assert card["licence"]["name"] == "CC BY 4.0"


def test_air_anomaly(client):
    states = client.anomalies(all=True)
    assert all({"node", "sensor", "anomalous", "z"} <= set(state) for state in states)
    series = [{"ts": minute * 60_000, "raw": 900 + minute % 3} for minute in range(90)] + [{"ts": (90 + i) * 60_000, "raw": 1500} for i in range(20)]
    assert client.predict("air-anomaly", {"readings": series})["now"]["anomalous"]


def test_ai_module(client):
    assert {"air-anomaly", "smell-events"} <= {model["id"] for model in client.models()}
    prediction = client.predict("smell-events", [0.6, 0.4, 2.8, 0.1])
    assert prediction is None or 0 <= prediction["confidence"] <= 1
