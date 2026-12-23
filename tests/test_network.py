import json
import pathlib
import socket
import ssl
import subprocess
import sys
import threading
import time

import duckdb
import httpx
import numpy as np
import pytest
import uvicorn
from fastapi.testclient import TestClient

from harmonifl import cli, coordinator, fl, pki, query
from harmonifl.dp import DPConfig
from harmonifl.ledger import Ledger
from harmonifl.node_service import HospitalNode, create_app
from harmonifl.policy import CountBudget, Policy


def _clients(network, tmp_path, policies=None, token=None):
    out = []
    for i in network:
        node = HospitalNode(i, (policies or {}).get(i.hospital_id), tmp_path / f"h{i.hospital_id}.ledger.jsonl")
        out.append(coordinator.NodeClient(TestClient(create_app(node, token=token)), token))
    return out


@pytest.fixture
def serve():
    """Runs a node app as a real HTTP server on localhost; returns its URL and a function that kills it."""
    servers = []

    def stop(server, thread):
        server.should_exit = True
        thread.join()

    def start(app):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.01)
        servers.append((server, thread))
        return f"http://127.0.0.1:{sock.getsockname()[1]}", lambda: stop(server, thread)

    yield start
    for server, thread in servers:
        stop(server, thread)


class _KilledAfterShares(coordinator.NodeClient):
    """Its node's server is shut down after the share round, before it can send its masked vector."""

    def __init__(self, http, kill):
        super().__init__(http)
        self.kill = kill

    def post(self, path, body=None):
        if path.endswith("/contribute"):
            self.kill()
        return super().post(path, body)


@pytest.mark.parametrize("min_secagg_k", [3, 5])
def test_secure_sum_over_http_survives_a_node_killed_mid_round(network, tmp_path, serve, min_secagg_k):
    nodes = [HospitalNode(i, Policy(hospital_id=str(i.hospital_id), min_secagg_k=min_secagg_k),
                          tmp_path / f"h{i.hospital_id}.ledger.jsonl") for i in network]
    victim, clients = nodes[2].id, {}
    for n in nodes:
        url, kill = serve(create_app(n))
        http = httpx.Client(base_url=url)
        clients[n.id] = _KilledAfterShares(http, kill) if n.id == victim else coordinator.NodeClient(http)
    survivors = [n for n in nodes if n.id != victim]
    if min_secagg_k > len(survivors):  # every hospital requires all 5: none will unmask a sum of 4
        with pytest.raises(coordinator.NodeRefused, match="min_secagg_k"):
            coordinator.secure_sum(clients, "norm_stats", "norm|all")
        return
    total = coordinator.secure_sum(clients, "norm_stats", "norm|all")
    np.testing.assert_allclose(total, sum(n.node.stats_contribution() for n in survivors), atol=1e-6)
    released = [e for n in nodes for e in n.ledger.entries() if e["kind"] == "release"]
    assert sum(e["what"] == "masked norm_stats vector" for e in released) == len(survivors)
    assert [e["dropped"] for e in released if e["what"] == "secure-aggregation shares"] == [[victim]] * len(survivors)


@pytest.mark.parametrize("dp", [None, DPConfig(3.0)])
def test_networked_federation_equals_in_process_simulator(network, frames, tmp_path, dp):
    cfg = fl.FLConfig(mode="hier", rounds=3, region_rounds=2, secagg="regional", min_k=3, dp=dp, lr=0.3)
    sim = fl.run([fl.Node(i, frames[i.hospital_id]) for i in network], cfg)
    ledger = Ledger(tmp_path / "coord.jsonl")
    net = coordinator.run(_clients(network, tmp_path), cfg, ledger, log=lambda *_: None)
    assert net.best_round == sim.best_round
    np.testing.assert_allclose(net.weights, sim.weights, atol=1e-6)
    np.testing.assert_allclose(net.norm[0], sim.norm[0], rtol=1e-6)
    if dp is not None:
        assert set(net.epsilons) == set(sim.epsilons)
        for k in sim.epsilons:
            assert abs(net.epsilons[k] - sim.epsilons[k]) < 1e-9
    assert all(g["passed"] for g in net.gate.values())
    assert sum(net.bytes_per_node.values()) > 0 and ledger.verify()
    assert "Networked federation run" in coordinator.report(net)


def test_nodes_refuse_reused_contexts_small_groups_and_bad_tokens(network, tmp_path):
    clients = _clients(network[:2], tmp_path, token="s3cret")
    a, b = clients
    a.meta, b.meta = a.get("/info"), b.get("/info")
    keys = {c.meta["node_id"]: c.post("/secagg/ctx1/key") for c in clients}
    with pytest.raises(coordinator.NodeRefused, match="majority"):  # 1 of 2 shares would open a secret
        a.post("/secagg/ctx1/shares", {"keys": keys, "t": 1})
    a.post("/secagg/ctx1/shares", {"keys": keys, "t": 2})
    sealed = b.post("/secagg/ctx1/shares", {"keys": keys, "t": 2})["shares"]
    with pytest.raises(coordinator.NodeRefused, match="min_secagg_k"):  # default policy: groups of >= 3
        a.post("/secagg/ctx1/contribute", {"op": "norm_stats", "shares": {b.meta["node_id"]: sealed[a.meta["node_id"]]}})
    with pytest.raises(coordinator.NodeRefused, match="already used"):
        a.post("/secagg/ctx1/key")
    bad = coordinator.NodeClient(a.http, token="wrong")
    with pytest.raises(Exception, match="401"):
        bad.get("/info")


def test_node_policy_refuses_training_above_its_epsilon(network, tmp_path):
    strict = {network[0].hospital_id: Policy(hospital_id=str(network[0].hospital_id), max_training_epsilon=1.0)}
    cfg = fl.FLConfig(mode="flat", rounds=1, secagg="regional", min_k=3, dp=DPConfig(3.0))
    with pytest.raises(coordinator.NodeRefused, match="max_training_epsilon"):
        coordinator.run(_clients(network, tmp_path, strict), cfg, log=lambda *_: None)
    entries = Ledger(tmp_path / f"h{network[0].hospital_id}.ledger.jsonl").entries()
    assert any(e["kind"] == "refusal" and e["rule"] == "max_training_epsilon" for e in entries)


def test_node_count_draws_fresh_noise_whatever_seed_is_sent(network, tmp_path):
    info = network[0]
    pol = Policy(hospital_id=str(info.hospital_id), min_cell=1)
    http = TestClient(create_app(HospitalNode(info, pol, tmp_path / "h.ledger.jsonl")))
    body = {"query": {"group_by": ["age_band", "sex"], "epsilon": 0.1}, "seed": 0}
    first, second = (http.post("/v1/count", json=body).json()["cells"] for _ in range(2))
    con = duckdb.connect(info.db_path, read_only=True)
    q = query.CountQuery(group_by=("age_band", "sex"), epsilon=0.1)
    seed0 = query.answer(con, q, pol, CountBudget(pol), np.random.default_rng(0))["cells"]  # the old answer to seed 0
    con.close()
    assert first != second and seed0 not in (first, second)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tls(trust, cert=None) -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=trust)
    if cert:
        ctx.load_cert_chain(f"{cert}.pem", f"{cert}.key")
    return ctx


def test_nodes_over_mutual_tls_answer_only_the_coordinator(network, frames, tmp_path):
    """Real `harmonifl node serve` processes with mutual TLS: a study over HTTPS gives the simulator's model, and
    the nodes drop every caller that lacks the coordinator's certificate."""
    hospitals, net_dir, pk = network[:3], pathlib.Path(network[0].db_path).parents[1], tmp_path / "pki"
    cli.main(["pki", "init", "--network", str(net_dir), "--out", str(pk)])
    assert all(k.stat().st_mode & 0o077 == 0 for k in pk.glob("*.key"))  # private keys: owner only
    with pytest.raises(SystemExit):  # half the TLS flags must not mean plain HTTP
        cli.main(["node", "serve", "--network", str(net_dir), "--hospital", "1", "--tls-cert", str(pk / "x.pem")])
    procs, entries = [], []
    try:
        for i in hospitals:
            port, own = _free_port(), pk / f"hospital-{i.hospital_id}"
            procs.append(subprocess.Popen(
                [sys.executable, "-m", "harmonifl.cli", "node", "serve", "--network", str(net_dir),
                 "--hospital", str(i.hospital_id), "--port", str(port), "--ledger", str(tmp_path / f"{own.name}.jsonl"),
                 "--tls-cert", f"{own}.pem", "--tls-key", f"{own}.key", "--tls-ca", str(pk / "ca.pem")]))
            entries.append({"url": f"https://127.0.0.1:{port}", "ca": "pki/ca.pem", "cert": "pki/coordinator.pem",
                            "key": "pki/coordinator.key"})
        (tmp_path / "nodes.json").write_text(json.dumps(entries))
        clients = coordinator.load_nodes(tmp_path / "nodes.json")
        for c in clients:  # wait until each node answers
            for _ in range(600):
                try:
                    c.get("/info")
                    break
                except httpx.TransportError:
                    time.sleep(0.1)
        cfg = fl.FLConfig(mode="flat", rounds=1, region_rounds=1, secagg="regional", min_k=3, lr=0.3)
        net = coordinator.run(clients, cfg, log=lambda *_: None)
        sim = fl.run([fl.Node(i, frames[i.hospital_id]) for i in hospitals], cfg)
        np.testing.assert_allclose(net.weights, sim.weights, atol=1e-6)

        url, other = entries[0]["url"] + "/v1/info", tmp_path / "other"
        pki.init(other, [i.hospital_id for i in hospitals])  # a second, unrelated network
        for caller in (_tls(pk / "ca.pem"), _tls(pk / "ca.pem", other / "coordinator"),  # no certificate; another CA's
                       _tls(pk / "ca.pem", pk / f"hospital-{hospitals[1].hospital_id}")):  # a hospital's own
            with pytest.raises(httpx.TransportError):
                httpx.get(url, verify=caller)
        with pytest.raises(httpx.ConnectError, match="CERTIFICATE_VERIFY_FAILED"):  # its node isn't in our network
            httpx.get(url, verify=_tls(other / "ca.pem", other / "coordinator"))
        assert clients[0].get("/info")["hospital_id"] == hospitals[0].hospital_id  # still up: TLS refused them
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait()
