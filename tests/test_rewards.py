from roint.rewards import build_reward_tree, reward_leaf, verify_reward_proof

ME = "0x1111111111111111111111111111111111111111"
ANCHOR = "0xdfAeC4F07E5d89612464d74Babf88ddE216D4738"


def test_leaf_and_root_match_the_contracts():
    # Same reference values the dashboard and the TypeScript SDK pin (computed with ethers).
    assert reward_leaf(ME, 10**18) == "0xb38ec842db1cd54e5e5ce48491f1a404551e9726ebda349d0478e189e0996dd4"
    tree = build_reward_tree([{"account": ANCHOR, "cumulative": str(2 * 10**18)}, {"account": ME, "cumulative": str(10**18)}])
    assert tree.root == "0x146bc965522d6aa9df0ba9caa5049e18e6c7360fe27d2c6f829850937ae36cc0"


def test_every_proof_verifies_and_forgeries_dont():
    accounts = [f"0x{(i + 1):040x}" for i in range(5)]
    tree = build_reward_tree([{"account": a, "cumulative": i + 1} for i, a in enumerate(accounts)])
    for account, amount in tree.entries:
        assert verify_reward_proof(tree.root, account, amount, tree.proof(account))
    assert not verify_reward_proof(tree.root, accounts[0], 99, tree.proof(accounts[0]))
    assert tree.proof("0x" + "de" * 20) is None
    assert tree.total == 15
