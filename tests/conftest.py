import warnings

import duckdb
import pytest

from harmonifl import cohort, fl, synth
from harmonifl.network import build_network
from harmonifl.vocab import Vocabulary

warnings.filterwarnings("ignore")

SMALL = synth.SynthConfig(seed=3, regions={"Midwest": 2, "South": 2, "West": 1}, n_unknown_region=0,
                          stays_per_hospital=(150, 250))


@pytest.fixture(scope="session")
def tables():
    return synth.generate(SMALL)


@pytest.fixture(scope="session")
def network(tables, tmp_path_factory):
    return build_network(tables, tmp_path_factory.mktemp("net"))


@pytest.fixture(scope="session")
def frames(network):
    vocab = Vocabulary()
    out = {}
    for i in network:
        con = duckdb.connect(i.db_path, read_only=True)
        out[i.hospital_id] = cohort.build(con, vocab)
        con.close()
    return out


@pytest.fixture
def nodes(network, frames):
    return [fl.Node(i, frames[i.hospital_id]) for i in network]
