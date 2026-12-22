# 17. Networked federation: hospitals as separate services

Until v0.6 every hospital was a Python object inside one program. From v0.7 each hospital can run as **its own process (or machine or container)** answering a small HTTP API, and a coordinator runs the study over the network. This is the "realistic scenario" layer from the discussion with Helen ([docs/14](14-meetings-and-next-steps.md)).

## Try it

```bash
bash scripts/network_demo.sh runs/network_demo 3     # 6 hospital processes + coordinator, DP epsilon = 3
cat runs/network_demo/run/report.md
```

On the development machine (2 CPU cores) this trains 10 national rounds over 6 hospital processes in about 10 seconds and moves about 2.3 MB in total. Most of that is the encrypted Shamir shares of secure aggregation, which outweigh this small model's updates.

By hand:

```bash
harmonifl build-synthetic --out runs/net --small               # 6 synthetic hospitals
harmonifl policy init --network runs/net/network               # one policy file per hospital
harmonifl node serve --network runs/net/network --hospital 1 --port 9101 --token T &
# ... one per hospital ...
harmonifl coordinate --nodes nodes.json --out runs/net/run --epsilon 3
```

`nodes.json` is a list of `{"url": "http://host:port", "token": "T"}`.

## What runs where

| Process | Holds | Code |
|---|---|---|
| Hospital node (one per hospital) | Its own OMOP database, its policy file, its own ledger | `harmonifl/node_service.py` |
| Coordinator | Node addresses, the study configuration, the network ledger, the released model | `harmonifl/coordinator.py` |

## Node API (`/v1`)

| Method and path | Returns | Policy check |
|---|---|---|
| `GET /info` | node id, hospital id, region, policy hash | — |
| `POST /dq` `{reference}` | quality-gate result (count checks as pass/fail only) | `dq_summary` |
| `POST /secagg/{context}/key` | one-time X25519 public keys for this context: one for masks, one for encrypting shares | context never used before |
| `POST /secagg/{context}/shares` `{keys, t}` | the node's Shamir shares, each **encrypted** to the member that will hold it | t is a majority of the group |
| `POST /secagg/{context}/contribute` `{op, shares, args}` | the node's **double-masked** vector | group size ≥ `min_secagg_k`, plus the op's rule |
| `POST /secagg/{context}/reveal` `{survivors}` | the shares that remove the survivors' self-masks and the dropped members' masks | survivors ≥ `min_secagg_k` and ≥ t |
| `POST /normalize` `{mean, std}` | ok | — |
| `POST /train/setup` `{cfg}` | ok (the node calibrates its own DP noise) | — |
| `GET /train/epsilon` | the epsilon this hospital has spent | — |
| `POST /evaluate` `{weights, model}` | summary metrics on its test split | `stats` |
| `POST /count` `{query}` | a stratified count at the detail its policy allows | `counts`, count budget |

Secure-aggregation operations (`op`): `dq_reference` (death-share counts), `norm_stats` (sums, sums of squares, counts), `train` (one local training step from the given weights, returned as `(w_i − w_g)·n, n`), `val_loss` (validation loss sum and count).

## Secure aggregation over HTTP

The double-masking protocol of [docs/09](09-privacy.md#dropped-hospitals-double-masking), in four calls per node:

1. **Keys.** For a fresh context, each node makes two X25519 key pairs (one for masks, one for encrypting shares) and a self-mask seed, and returns the two public keys.
2. **Shares.** The coordinator sends every node the group's public keys and the threshold t, a majority of the group. Each node splits its mask key and its seed into t-of-n Shamir shares and returns each one encrypted to its holder (ChaCha20-Poly1305 under a key from the pair's encryption keys). The coordinator relays them unread.
3. **Contribute.** Each node gets the shares addressed to it and the operation, computes its vector, adds its pairwise masks (X25519 + HKDF + ChaCha20) and its self-mask, and returns the masked vector. The members whose shares it received, plus itself, are the group it masks with.
4. **Reveal.** The coordinator tells the nodes that sent a vector who the survivors are. Each returns its share of every survivor's seed and of every dropped member's mask key, never both for one member, and **deletes the round**. The coordinator adds the masked vectors and removes the masks; only the survivors' total remains.

A node that stops answering at any step drops out of that round. If at least t nodes send vectors and reveal, the result is the exact sum over the nodes that sent vectors; otherwise the round fails. `test_secure_sum_over_http_survives_a_node_killed_mid_round` runs five nodes as real HTTP servers and shuts one down after the share round: the sum equals the other four's exactly.

The share-encryption keys are separate from the mask keys because the coordinator rebuilds a dropped node's mask key. If that key also opened the shares the node had sent, the coordinator could rebuild its seed too and unmask a late vector.

Nodes refuse:

- a reused context (reusing masks with different inputs would leak the difference);
- a threshold that isn't a majority (with a majority, no story about who dropped can collect both secrets of one node);
- a group, or a set of survivors, smaller than their policy's `min_secagg_k`, so a coordinator can't isolate one hospital in a small group or a small sum.

## Same answer as the simulator

`tests/test_network.py` runs the same network through the in-process simulator and through the HTTP nodes and checks that the trained weights agree to 1e-6, the best round is the same, and every hospital's epsilon matches, with and without DP. Everything measured in the simulator therefore carries over to the networked version.

## Each hospital's own record

Every node writes its own ledger (default: next to its database, `*.ledger.jsonl`): its policy hash at start-up, every masked vector it released (with the context and group size), every reveal of shares (with the number of survivors and the hospitals it was told had dropped), every evaluation summary and count, its final epsilon, and every refusal. That is the hospital's audit trail, independent of the coordinator's.

## Containers

`Dockerfile` and `docker-compose.yml` (three hospitals + coordinator) are included but **have not been built yet**: the development environment has no Docker daemon. Building and running them is issue #8.

## Limits

- Authentication is a shared bearer token per node (issue #9); mTLS is the target.
- Each secure-aggregation round survives nodes that stop answering, but the rest of a study doesn't yet: the coordinator still expects every node for the quality-gate verdicts, normalisation, evaluation and epsilon, so a study with a dead node stops at the next of those calls (issue #10).
- The coordinator is trusted to send the right group membership; nodes defend only against groups that are too small.
- Evaluation summaries are per hospital (pooled AUROC would need individual predictions to leave).
