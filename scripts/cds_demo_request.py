"""Demo client: send one synthetic ICU patient to a running `harmonifl serve`, like an EHR would.

    harmonifl serve --model runs/demo/models/E7_eps3.npz &
    python scripts/cds_demo_request.py [--url http://127.0.0.1:8080] [--hospital 1] [--patient 0]
"""
import argparse
import json

import httpx

from harmonifl import synth
from harmonifl.adapters import fhir
from harmonifl.omop import load_source_to_concept_map
from harmonifl.vocab import Vocabulary

p = argparse.ArgumentParser()
p.add_argument("--url", default="http://127.0.0.1:8080")
p.add_argument("--hospital", type=int, default=1)
p.add_argument("--patient", type=int, default=0, help="index of the ICU stay to send")
a = p.parse_args()

res = fhir.render(synth.split_by_hospital(synth.generate())[a.hospital], load_source_to_concept_map(Vocabulary()))
enc = [e for e in res["Encounter"] if "partOf" in e][a.patient]
pat = next(x for x in res["Patient"] if x["id"] == enc["subject"]["reference"].split("/")[1])
obs = [o for o in res["Observation"] if o["encounter"]["reference"] == f"Encounter/{enc['id']}"]
body = {"hook": "patient-view", "hookInstance": "demo", "context": {"patientId": pat["id"], "encounterId": enc["id"]},
        "prefetch": {"patient": pat, "encounter": enc,
                     "observations": {"resourceType": "Bundle", "type": "searchset",
                                      "entry": [{"resource": o} for o in obs]}}}
service = httpx.get(f"{a.url}/cds-services").json()["services"][0]["id"]
print(json.dumps(httpx.post(f"{a.url}/cds-services/{service}", json=body).json(), indent=2))
