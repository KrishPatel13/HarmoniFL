import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from harmonifl import cds, fl, synth
from harmonifl.adapters import fhir
from harmonifl.omop import load_source_to_concept_map
from harmonifl.vocab import Vocabulary


def test_cds_hooks_card_matches_federated_cohort_features(nodes, tables, frames, tmp_path):
    res = fl.run(nodes, fl.FLConfig(mode="hier", rounds=3, min_k=1, secagg="regional"))
    fl.save_model(tmp_path / "m.npz", res, {"artifact_id": "test", "hospitals": len(nodes), "epsilon_max": None,
                                             "delta": None, "unit_of_privacy": "patient"})
    client = TestClient(cds.create_app(str(tmp_path / "m.npz")))
    assert client.get("/cds-services").json()["services"][0]["hook"] == "patient-view"

    # One cohort patient, rendered as FHIR the way an EHR would send it.
    hid = 1
    row = frames[hid].iloc[0]
    res_fhir = fhir.render(synth.split_by_hospital(tables)[hid], load_source_to_concept_map(Vocabulary()))
    enc = next(e for e in res_fhir["Encounter"] if e["id"] == f"icu-{row.visit_detail_id}")
    pat = next(p for p in res_fhir["Patient"] if p["id"] == enc["subject"]["reference"].split("/")[1])
    obs = [o for o in res_fhir["Observation"] if o["encounter"]["reference"] == f"Encounter/icu-{row.visit_detail_id}"]

    df, info = cds.features_from_fhir(pat, obs, enc)
    cohort_row = frames[hid][frames[hid].visit_detail_id == row.visit_detail_id]
    np.testing.assert_allclose(df[fl.FEATURES].to_numpy(float), cohort_row[fl.FEATURES].to_numpy(float),
                               rtol=1e-6, equal_nan=True)

    body = {"hook": "patient-view", "hookInstance": "x", "context": {"patientId": pat["id"]},
            "prefetch": {"patient": pat, "encounter": enc,
                         "observations": {"resourceType": "Bundle", "entry": [{"resource": o} for o in obs]}}}
    card = client.post(f"/cds-services/{cds.SERVICE_ID}", json=body).json()["cards"][0]
    expected = float(fl.score_frame(fl.load_model(tmp_path / "m.npz"), cohort_row)[0])
    assert card["indicator"] in {"info", "warning", "critical"} and len(card["summary"]) <= 140
    assert f"{expected:.1%}" in card["detail"]
    assert client.post(f"/cds-services/{cds.SERVICE_ID}", json={"prefetch": {}}).status_code == 412
    assert isinstance(pd.Timestamp(info["t0"]), pd.Timestamp)

    # A hospital admission alone cannot anchor the ICU prediction window.
    url = f"/cds-services/{cds.SERVICE_ID}"
    body["prefetch"]["encounter"] = {**enc, "type": [{"text": "Hospital"}]}
    assert client.post(url, json=body).status_code == 412
    body["prefetch"]["encounter"] = {**enc, "period": {"start": enc["period"]["start"],
                                                        "end": enc["period"]["start"]}}
    assert client.post(url, json=body).json() == {"cards": []}
    body["prefetch"]["encounter"] = enc
    body["prefetch"]["observations"]["entry"] = [
        {"resource": {**o, "subject": {"reference": "Patient/another"}}} for o in obs]
    assert "Not enough" in client.post(url, json=body).json()["cards"][0]["summary"]
