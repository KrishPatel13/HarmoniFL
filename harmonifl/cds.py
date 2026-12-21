"""HL7 CDS Hooks service: a released HarmoniFL model scores ICU mortality risk on `patient-view`.

The EHR sends FHIR R4 data (prefetch: Patient, the ICU Encounter, Observations); the service
builds exactly the features the federated cohort used (first 24 h of the ICU stay, same LOINC
codes, UCUM conversions and plausibility filter) and returns one CDS card. No data is stored.
Indicator thresholds (10% / 30%) are illustrative, not clinically validated.
"""
from __future__ import annotations

import uuid

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException

from . import fl
from .cohort import AGGS, FEATURES
from .vocab import BY_LOINC, MEASURES, normalize

SERVICE_ID = "harmonifl-icu-mortality"
LOINC = "http://loinc.org"
MAPPED = {"final", "amended", "corrected"}


def discovery() -> dict:
    codes = ",".join(f"{LOINC}|{m.loinc}" for m in MEASURES)
    return {"services": [{
        "hook": "patient-view", "id": SERVICE_ID, "title": "ICU mortality risk (HarmoniFL research prototype)",
        "description": "In-hospital mortality risk from the first 24 h of the ICU stay; model trained by "
                       "federated learning. Simulation only.",
        "prefetch": {"patient": "Patient/{{context.patientId}}", "encounter": "Encounter/{{context.encounterId}}",
                     "observations": f"Observation?patient={{{{context.patientId}}}}&code={codes}"}}]}


def _utc(value: str) -> pd.Timestamp:
    return pd.Timestamp(value).tz_convert(None) if pd.Timestamp(value).tzinfo else pd.Timestamp(value)


def features_from_fhir(patient: dict, observations: list[dict], encounter: dict | None = None,
                       window_hours: int = 24) -> tuple[pd.DataFrame, dict]:
    rows = []
    for o in observations:
        q = o.get("valueQuantity")
        code = next((c.get("code") for c in o.get("code", {}).get("coding", []) if c.get("system") == LOINC), None)
        if encounter and (o.get("subject", {}).get("reference") != f"Patient/{patient['id']}" or
                          o.get("encounter", {}).get("reference") != f"Encounter/{encounter['id']}"):
            continue
        if o.get("status") not in MAPPED or q is None or code not in BY_LOINC:
            continue
        if q.get("system") != "http://unitsofmeasure.org" or "value" not in q or not o.get("effectiveDateTime"):
            continue
        m = BY_LOINC[code]
        value, ucum = normalize(m.key, float(q["value"]), q.get("code") or q.get("unit"))
        if ucum is not None and m.plausible[0] <= value <= m.plausible[1]:
            rows.append((m.key, _utc(o["effectiveDateTime"]), value))
    obs = pd.DataFrame(rows, columns=["key", "t", "v"])
    if encounter and encounter.get("period", {}).get("start"):
        t0 = _utc(encounter["period"]["start"])
    else:
        t0 = obs.t.min() if len(obs) else pd.Timestamp.now()
    obs["t"] = pd.to_datetime(obs["t"])
    obs = obs[(obs.t >= t0) & (obs.t < t0 + pd.Timedelta(hours=window_hours))]
    rec = dict.fromkeys(FEATURES, np.nan)
    rec["age"] = float(t0.year - int(patient["birthDate"][:4])) if patient.get("birthDate") else np.nan
    rec["male"] = 1.0 if patient.get("gender") == "male" else 0.0
    for key, g in obs.groupby("key"):
        for agg in AGGS:
            rec[f"{key}_{agg}"] = float(getattr(g.v, agg)())
    for m in MEASURES:
        rec[f"{m.key}_missing"] = float(np.isnan(rec[f"{m.key}_mean"]))
    present = sum(not np.isnan(rec[f"{m.key}_mean"]) for m in MEASURES)
    return pd.DataFrame([rec]), {"t0": str(t0), "observations_used": int(len(obs)), "measures_present": present}


def card(p: float, info: dict, model: dict) -> dict:
    indicator = "critical" if p >= 0.30 else "warning" if p >= 0.10 else "info"
    eps = model.get("epsilon_max")
    privacy = (f"local training budget ({eps:.1f}, {model['delta']:g}), excluding preprocessing and validation" if eps
               else "no differential privacy")
    detail = (f"**Estimated in-hospital mortality risk: {p:.1%}**\n\n"
              f"- Inputs: {info['measures_present']} of {len(MEASURES)} measurements, "
              f"{info['observations_used']} observations in the first 24 h of the ICU stay (from {info['t0']}).\n"
              f"- Model: {model['kind']} trained across {model['hospitals']} hospitals by hierarchical federated "
              f"learning with secure aggregation and {privacy} (`{model['artifact_id']}`).\n"
              "- Research prototype: not validated for clinical use; trained on data that may not "
              "represent this patient population.")
    return {"uuid": str(uuid.uuid4()), "summary": f"ICU mortality risk {p:.0%} (research prototype, not for clinical use)",
            "indicator": indicator, "detail": detail, "source": {"label": "HarmoniFL research prototype"}}


def create_app(model_path: str) -> FastAPI:
    model = fl.load_model(model_path)
    app = FastAPI(title="HarmoniFL CDS Hooks service")
    @app.get("/cds-services")
    def services() -> dict:
        return discovery()

    @app.post(f"/cds-services/{SERVICE_ID}")
    def patient_view(request: dict) -> dict:
        pre = request.get("prefetch") or {}
        if not pre.get("patient") or pre.get("observations") is None:
            raise HTTPException(status_code=412, detail="prefetch must include patient and observations")
        enc, pat = pre.get("encounter") or {}, pre["patient"]
        context = request.get("context", {})
        if (not enc.get("id") or not pat.get("id") or context.get("patientId") != pat["id"]
                or context.get("encounterId", enc["id"]) != enc["id"]
                or enc.get("subject", {}).get("reference") != f"Patient/{pat['id']}"
                or not any(t.get("text") == "ICU" for t in enc.get("type", []))
                or not enc.get("period", {}).get("start") or not pat.get("birthDate")):
            raise HTTPException(status_code=412, detail="Matched patient and dated ICU encounter required")
        try:
            start = _utc(enc["period"]["start"])
            now = pd.Timestamp.now(tz="UTC").tz_localize(None)
            end = _utc(enc["period"]["end"]) if enc["period"].get("end") else now
            if pd.isna(start) or pd.isna(end):
                raise ValueError("Invalid time")
            if min(now, end) < start + pd.Timedelta(hours=24) or start.year - int(pat["birthDate"][:4]) < 18:
                return {"cards": []}
            obs = [e["resource"] for e in pre["observations"].get("entry", [])]
            df, info = features_from_fhir(pat, obs, enc)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(status_code=422, detail="Invalid FHIR data") from exc
        if info["measures_present"] < 5:
            return {"cards": [{"summary": "Not enough ICU data in the first 24 h to estimate risk",
                               "indicator": "info", "source": {"label": "HarmoniFL research prototype"}}]}
        return {"cards": [card(float(fl.score_frame(model, df)[0]), info, model)]}

    return app
