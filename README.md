# roint — Python SDK for the ROInt Open API

[![PyPI](https://img.shields.io/pypi/v/roint)](https://pypi.org/project/roint/)
[![Python](https://img.shields.io/pypi/pyversions/roint)](https://pypi.org/project/roint/)
[![licence](https://img.shields.io/pypi/l/roint)](LICENSE)

Open sensor data from **ROInt Nodes** (ESP32 electronic noses around the world), with proofs on
the Peaq blockchain: nodes, raw readings, signed uploads and their Merkle proofs, daily open
datasets (CSV and Parquet, CC BY 4.0), guided sample sessions, smell events, tROINT rewards, and
AI modules. No dependencies; pandas and reward verification are optional.

```bash
pip install roint                 # client + proof verification (standard library only)
pip install "roint[pandas]"       # DataFrames and Parquet
pip install "roint[rewards]"      # rebuild tROINT reward roots (keccak-256)
```

Package: [pypi.org/project/roint](https://pypi.org/project/roint/) · TypeScript: [`npm install @roint/sdk`](https://www.npmjs.com/package/@roint/sdk) ([roint-sdk](https://github.com/roint-network/roint-sdk))

## Quickstart

```python
from roint import Client

roint = Client()                          # no key: 30 requests/minute
# roint = Client(api_key="roint_...")     # free key (sign in with your wallet at roint.network/app/api): 300/minute

print(roint.network())                    # nodes, online, countries, uploads in 24 h …
for node in roint.nodes(origin="real"):   # pages are followed for you
    print(node["name"], node["place"]["city"], node["sensors"])

readings = list(roint.readings("302babc01a8f7d64", start="2026-10-31T00:00:00Z", sensor="MQ-3"))
```

Lists are iterators that follow pages; a `429` is retried after `Retry-After`; other errors raise
`roint.RointError` (`status`, `code`, `message`). `client.rate_limit` holds the last
`X-RateLimit-*` values.

| Area | Methods |
|---|---|
| Network | `network()`, `contracts()` |
| Nodes | `nodes(origin, country, sensor, online)`, `node(id)`, `readings(id, start, end, sensor)` (any span; fetched in 7-day windows), `uptime(id, range)` |
| Uploads & proofs | `uploads(node, quality, origin)`, `upload(hash)` (with Merkle proof), `commitments(kind, status)`, `commitment(id)` |
| Datasets | `datasets()`, `dataset_card(day)`, `download_dataset(day, format="csv"|"parquet", path, verify=True)` |
| Samples & events | `sessions(node, label, status, origin)`, `session(id)`, `events(node, labelled)` |
| Rewards | `rewards(address)`, `reward_epochs()`, `reward_epoch(n)` |
| AI | `anomalies(all, origin)`, `models()`, `model(id)`, `predict(id, input)` — `air-anomaly` takes `{"node": id}` or `{"readings": [...]}`, `smell-events` takes `{"features": [...]}` |

## Verify, don't trust

```python
from roint import Client, verify_upload

roint = Client()
upload = roint.upload(next(roint.uploads(quality="valid"))["hash"])
verify_upload(upload)   # Merkle proof → root, and root == data of its Peaq transaction
```

```python
roint.download_dataset("2026-10-30", path="day.csv")   # raises if the SHA-256 ≠ the published (on-chain) hash
```

```python
from roint.rewards import build_reward_tree   # pip install "roint[rewards]"

epoch = roint.reward_epoch(1)
assert build_reward_tree(epoch["entries"]).root == epoch["root"]
```

## pandas

```python
from roint.frames import dataset_frame, readings_frame   # pip install "roint[pandas]"

day = dataset_frame(roint, "2026-10-30")                 # Parquet: typed, plus simulated / city / country_code
real = day[~day.simulated & (day.quality == "ok")]
mq3 = readings_frame(roint, "302babc01a8f7d64", sensor="MQ-3").raw.resample("15min").mean()
```

Simulated nodes (the open node simulator) are marked `simulated: True` everywhere; pass
`origin="real"` to leave them out. MQ readings are raw and uncalibrated: compare change over time,
not absolute levels.

## Develop

```bash
pip install -e ".[dev]"
pytest                                                          # offline
ROINT_BASE_URL=http://localhost:3000/v1 pytest -m live          # against a running server
```

The offline tests pin the network server's own Merkle vector and the reward-tree values shared
with the [TypeScript SDK](https://www.npmjs.com/package/@roint/sdk) and the contracts. API contract: https://roint.network/v1/openapi.json ·
reference: https://roint.network/developers/reference.

Apache-2.0. Data returned by the API: CC BY 4.0.

## Contributing

Issues and pull requests are welcome. Read the [contributing guide](https://github.com/roint-network/.github/blob/main/CONTRIBUTING.md)
(branches, versions, CI) and the [code of conduct](https://github.com/roint-network/.github/blob/main/CODE_OF_CONDUCT.md). Report
vulnerabilities privately as described in [SECURITY.md](https://github.com/roint-network/.github/blob/main/SECURITY.md), never in a public issue.
Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Licence

Apache-2.0 (see [LICENSE](LICENSE)).
