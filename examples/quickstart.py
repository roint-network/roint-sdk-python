"""ROInt in 30 lines: the network, real nodes, a verified reading, a verified dataset, and AI.

    pip install roint          # optional: "roint[pandas]"
    python examples/quickstart.py [--base http://localhost:3000/v1]
"""

import sys

from roint import Client, verify_upload

base = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else "https://roint.network/v1"
roint = Client(base_url=base)

net = roint.network()
print(f"{net['nodes']} nodes ({net['simulatedNodes']} simulated) in {net['countries']} countries, {net['uploads24h']:,} uploads in 24 h")

for node in roint.nodes(origin="real"):
    print(f"  real node {node['name']:<16} {node['place']['city'] or '?':<12} {'+'.join(node['sensors'])}")

days = roint.datasets()
if days:
    day = days[-1]["day"]
    csv = roint.download_dataset(day)                       # raises unless the SHA-256 matches the on-chain hash
    print(f"dataset {day}: {len(csv.splitlines()) - 1} readings, hash matches the chain")
    first_upload = csv.decode().splitlines()[1].split(",")[-1]
    print("a reading from that day verifies to Peaq:", verify_upload(roint.upload(first_upload)))

model = roint.model("smell-events")
print(f"AI module {model['name']}: {model['metrics']['examples']} labelled examples, status {model['status']}")
print("predict:", roint.predict("smell-events", [0.6, 0.4, 2.8, 0.1]))
print("rate limit:", roint.rate_limit)
