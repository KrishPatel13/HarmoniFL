"""Synthetic eICU-shaped multi-hospital data. Development fixture only: NOT real patients.

Tables use eICU-CRD file and column names (hospital, patient, lab, vitalPeriodic,
vitalAperiodic, diagnosis), so the adapters written against this fixture run unchanged on the open
eICU demo and, on your own machine, on credentialed eICU-CRD.

Generative story (kept simple on purpose): each ICU stay has a latent severity s that
shifts labs/vitals and drives in-hospital mortality. Hospitals differ in case-mix, mortality
prevalence, unit conventions (some report SI units) and size, so federated experiments
see non-IID data with a known ground truth.
"""
from __future__ import annotations

import pathlib
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# eICU-CRD v2.0 hospital counts by region (25 hospitals have no region), for reference.
EICU_REGION_COUNTS = {"Midwest": 70, "South": 56, "West": 42, "Northeast": 15}

# key: (eICU labname, eICU unit string, mean, sd, severity coef, log-normal?, P(missing))
# For log-normal labs, sd and coef are on the log scale.
LABS = {
    "creatinine": ("creatinine", "mg/dL", 1.1, 0.45, 0.30, True, 0.03),
    "bun": ("BUN", "mg/dL", 20.0, 0.50, 0.30, True, 0.03),
    "sodium": ("sodium", "mmol/L", 139.0, 4.0, -0.6, False, 0.03),
    "potassium": ("potassium", "mmol/L", 4.1, 0.55, 0.12, False, 0.03),
    "glucose": ("glucose", "mg/dL", 135.0, 0.35, 0.12, True, 0.03),
    "wbc": ("WBC x 1000", "K/mcL", 10.5, 0.45, 0.18, True, 0.05),
    "hemoglobin": ("Hgb", "g/dL", 11.2, 2.0, -0.6, False, 0.05),
    "hematocrit": ("Hct", "%", 33.5, 6.0, -1.8, False, 0.05),
    "platelets": ("platelets x 1000", "K/mcL", 210.0, 0.45, -0.20, True, 0.05),
    "bicarbonate": ("bicarbonate", "mmol/L", 24.0, 4.0, -2.2, False, 0.05),
    "lactate": ("lactate", "mmol/L", 1.6, 0.55, 0.40, True, 0.50),
}

# Correctly labelled SI conventions used by some hospitals: (unit string, multiplier from eICU unit).
SI_UNITS = {
    "creatinine": ("umol/L", 88.42),
    "bun": ("mmol/L", 1 / 2.8),
    "glucose": ("mmol/L", 1 / 18.016),
    "hemoglobin": ("g/L", 10.0),
}

# vitalPeriodic column: (mean, between-stay sd, within-stay sd, severity coef)
VITALS = {
    "heartrate": (88.0, 12.0, 6.0, 7.0),
    "respiration": (19.0, 3.5, 2.5, 2.0),
    "sao2": (96.5, 1.5, 1.2, -1.2),
    "temperature": (37.0, 0.45, 0.25, 0.15),
    "systemicsystolic": (120.0, 14.0, 8.0, -8.0),
    "systemicdiastolic": (62.0, 9.0, 6.0, -4.0),
    "systemicmean": (82.0, 10.0, 6.0, -6.0),
}
NONINVASIVE = {"noninvasivesystolic": "systemicsystolic", "noninvasivediastolic": "systemicdiastolic",
               "noninvasivemean": "systemicmean"}

UNIT_TYPES = ["Med-Surg ICU", "MICU", "CCU-CTICU", "Neuro ICU", "Cardiac ICU", "SICU"]
# Diagnosis entries as eICU writes them: heading, ICD-9 and ICD-10 codes, share of stays, severity coef (log odds).
# The shares are close to eICU's (Sheikhalishahi et al., PLOS ONE 2020). As in eICU, some entries have no code.
DIAGNOSES = [
    ("cardiovascular|shock / hypotension|sepsis", "038.9, A41.9", 0.10, 0.5),
    ("cardiovascular|shock / hypotension|septic shock", "785.52, R65.21", 0.05, 0.9),
    ("cardiovascular|shock / hypotension|cardiogenic shock", "785.51, R57.0", 0.02, 0.9),
    ("pulmonary|pulmonary infections|pneumonia", "486, J18.9", 0.12, 0.3),
    ("pulmonary|respiratory failure|acute respiratory failure", "518.81, J96.00", 0.22, 0.6),
    ("pulmonary|respiratory failure|failure to wean", "", 0.02, 0.6),
    ("pulmonary|disorders of the airways|COPD", "496, J44.9", 0.09, 0.1),
    ("cardiovascular|ventricular disorders|congestive heart failure", "428.0, I50.9", 0.10, 0.2),
    ("cardiovascular|chest pain / ASHD|acute coronary syndrome|acute myocardial infarction (no ST elevation)",
     "410.71, I21.4", 0.08, 0.1),
    ("cardiovascular|chest pain / ASHD|coronary artery disease", "", 0.07, 0.0),
    ("cardiovascular|arrhythmias|atrial fibrillation", "427.31, I48.0", 0.14, 0.2),
    ("cardiovascular|vascular disorders|hypertension", "401.9, I10", 0.21, -0.1),
    ("neurologic|disorders of vasculature|stroke", "436, I67.8", 0.09, 0.1),
    ("renal|disorder of kidney|acute renal failure", "584.9, N17.9", 0.14, 0.6),
    ("renal|disorder of kidney|chronic kidney disease", "585.9, N18.9", 0.09, 0.2),
    ("endocrine|glucose metabolism|diabetes mellitus", "", 0.14, 0.0),
    ("endocrine|glucose metabolism|DKA", "250.13, E10.1", 0.03, 0.1),
    ("gastrointestinal|GI bleeding / PUD|upper GI bleeding", "578.9, K92.2", 0.07, 0.1),
    ("gastrointestinal|hepatic disease|hepatic dysfunction|with cirrhosis", "571.5, K74.60", 0.04, 0.4),
    ("hematology|bleeding and red blood cell disorders|anemia", "", 0.10, 0.2),
]
ETHNICITIES = ["Caucasian", "African American", "Hispanic", "Asian", "Native American", "Other/Unknown"]
ADMIT_SOURCES = ["Emergency Department", "Operating Room", "Floor", "Direct Admit", "Other Hospital"]


@dataclass
class SynthConfig:
    regions: dict[str, int] = field(
        default_factory=lambda: {"Midwest": 7, "South": 6, "West": 5, "Northeast": 3})
    n_unknown_region: int = 1
    stays_per_hospital: tuple[int, int] = (150, 900)  # log-uniform range
    si_unit_hospital_rate: float = 0.2
    multi_stay_rate: float = 0.12        # patients with a readmission to the same hospital
    cross_hospital_rate: float = 0.0     # patients who also have a stay at another hospital
    vital_interval_min: int = 60         # eICU records 5-min medians; hourly keeps the fixture small
    seed: int = 0


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def _intercept_for_prevalence(lin: np.ndarray, prevalence: float) -> float:
    lo, hi = -15.0, 15.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if _sigmoid(mid + lin).mean() > prevalence:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def _hospitals(cfg: SynthConfig, rng: np.random.Generator) -> pd.DataFrame:
    regions = [r for r, n in cfg.regions.items() for _ in range(n)] + [None] * cfg.n_unknown_region
    n = len(regions)
    lo, hi = cfg.stays_per_hospital
    stays = np.exp(rng.uniform(np.log(lo), np.log(hi), n)).astype(int)
    teaching = rng.random(n) < 0.12
    stays = np.where(teaching, (stays * 1.6).astype(int), stays)
    beds = pd.cut(stays, [0, 250, 500, 800, np.inf], labels=["<100", "100 - 249", "250 - 499", ">= 500"])
    return pd.DataFrame({
        "hospitalid": np.arange(n) + 1,
        "numbedscategory": beds.astype(str),
        "teachingstatus": teaching,
        "region": regions,
        "n_stays": stays,
        "casemix": rng.normal(0, 0.35, n) + 0.2 * teaching,
        "prevalence": rng.uniform(0.05, 0.17, n),
        "si_units": rng.random(n) < cfg.si_unit_hospital_rate,
    })


def generate(cfg: SynthConfig | None = None) -> dict[str, pd.DataFrame]:
    """Return eICU-schema tables plus a `_truth` table (severity, label) for tests."""
    cfg = cfg or SynthConfig()
    rng = np.random.default_rng(cfg.seed)
    hosp = _hospitals(cfg, rng)

    rows, next_stay, next_hss, next_pid = [], 100_000, 500_000, 0
    for h in hosp.itertuples():
        n_patients = max(20, int(h.n_stays / (1 + cfg.multi_stay_rate)))
        for _ in range(n_patients):
            next_pid += 1
            pid = f"{h.hospitalid % 1000:03d}-{next_pid:06d}"
            n_stays = 2 if rng.random() < cfg.multi_stay_rate else 1
            sites = [h.hospitalid] * n_stays
            if rng.random() < cfg.cross_hospital_rate:
                sites.append(int(rng.choice(hosp.hospitalid[hosp.hospitalid != h.hospitalid])))
            year = int(rng.choice([2014, 2015]))
            for visit, site in enumerate(sites):
                next_stay += 1
                next_hss += 1
                rows.append((next_stay, next_hss, pid, site, year + (visit > 0) * int(rng.random() < 0.3)))
    stays = pd.DataFrame(rows, columns=["patientunitstayid", "patienthealthsystemstayid", "uniquepid",
                                        "hospitalid", "hospitaldischargeyear"])
    n = len(stays)
    h_idx = stays.hospitalid.values - 1
    severity = rng.normal(hosp.casemix.values[h_idx], 1.0)
    age = np.clip(rng.normal(63 + 4 * severity, 16), 15, 99).round()
    lin = 1.4 * severity + 0.03 * (age - 63)
    alpha = np.zeros(n)
    for hid, idx in stays.groupby("hospitalid").indices.items():
        alpha[idx] = _intercept_for_prevalence(lin[idx], hosp.prevalence.values[hid - 1])
    died = rng.random(n) < _sigmoid(alpha + lin)
    died &= stays.groupby("uniquepid").cumcount(ascending=False).values == 0  # only a last stay can end in death

    icu_los = np.clip(np.exp(rng.normal(np.log(50) + 0.25 * severity, 0.7)), 4, 720) * 60  # minutes
    pre_icu = -rng.uniform(0, 2 * 1440, n)
    ward_after = np.exp(rng.normal(np.log(72), 0.8)) * 60
    died_in_icu = died & (rng.random(n) < 0.7)
    unit_dis = icu_los.round()
    hosp_dis = np.where(died_in_icu, unit_dis, unit_dis + ward_after.round())

    patient = pd.DataFrame({
        "patientunitstayid": stays.patientunitstayid,
        "patienthealthsystemstayid": stays.patienthealthsystemstayid,
        "uniquepid": stays.uniquepid,
        "gender": rng.choice(["Male", "Female"], n, p=[0.54, 0.46]),
        "age": np.where(age >= 90, "> 89", age.astype(int).astype(str)),
        "ethnicity": rng.choice(ETHNICITIES, n, p=[0.77, 0.11, 0.04, 0.02, 0.01, 0.05]),
        "hospitalid": stays.hospitalid,
        "unittype": rng.choice(UNIT_TYPES, n),
        "unitadmitsource": rng.choice(ADMIT_SOURCES, n),
        "unitvisitnumber": 1,
        "unitstaytype": "admit",
        "admissionweight": np.clip(rng.normal(84, 22, n), 35, 250).round(1),
        "hospitaladmitoffset": pre_icu.round().astype(int),
        "hospitaldischargeyear": stays.hospitaldischargeyear,
        "hospitaldischargeoffset": hosp_dis.astype(int),
        "hospitaldischargelocation": np.where(died, "Death", "Home"),
        "hospitaldischargestatus": np.where(died, "Expired", "Alive"),
        "unitdischargeoffset": unit_dis.astype(int),
        "unitdischargelocation": np.where(died_in_icu, "Death", "Floor"),
        "unitdischargestatus": np.where(died_in_icu, "Expired", "Alive"),
    })

    lab = _labs(patient, severity, hosp, rng)
    vp, va = _vitals(patient, severity, cfg, rng)
    diagnosis = _diagnoses(patient, severity, len(hosp), cfg.seed)
    truth = pd.DataFrame({"patientunitstayid": stays.patientunitstayid, "hospitalid": stays.hospitalid,
                          "severity": severity, "died": died})
    hospital = hosp[["hospitalid", "numbedscategory", "teachingstatus", "region"]].copy()
    meta = hosp[["hospitalid", "si_units", "prevalence", "casemix"]]
    return {"hospital": hospital, "patient": patient, "lab": lab, "vitalPeriodic": vp,
            "vitalAperiodic": va, "diagnosis": diagnosis, "_truth": truth, "_meta": meta}


def _labs(patient, severity, hosp, rng) -> pd.DataFrame:
    n = len(patient)
    # 1-3 draws in the first 24 h, 0-2 between 24-48 h (tests the leakage cutoff), some pre-ICU.
    n_early = rng.integers(1, 4, n)
    n_late = rng.integers(0, 3, n)
    pre = rng.random(n) < 0.3
    offsets, owners = [], []
    for i in range(n):
        offs = list(rng.uniform(0, 1440, n_early[i])) + list(rng.uniform(1440, 2880, n_late[i]))
        if pre[i]:
            offs.append(rng.uniform(-360, 0))
        offs = [o for o in offs if o <= patient.unitdischargeoffset.iat[i]] or [rng.uniform(0, 60)]
        offsets += offs
        owners += [i] * len(offs)
    owners, offsets = np.array(owners), np.round(offsets).astype(int)
    si = hosp.set_index("hospitalid").si_units.reindex(patient.hospitalid.values).values[owners]
    calib = rng.normal(1.0, 0.03, (len(hosp), len(LABS)))  # per-hospital analyser calibration

    frames = []
    for j, (key, (name, unit, mean, sd, coef, log, p_miss)) in enumerate(LABS.items()):
        has = rng.random(n) >= p_miss
        keep = has[owners]
        s = severity[owners][keep]
        eps = rng.normal(0, sd, keep.sum())
        stay_effect = rng.normal(0, sd * 0.5, n)[owners][keep]
        if log:
            val = np.exp(np.log(mean) + coef * s + eps * 0.4 + stay_effect)
        else:
            val = mean + coef * s + eps * 0.4 + stay_effect
        val = val * calib[patient.hospitalid.values[owners][keep] - 1, j]
        units = np.full(keep.sum(), unit, dtype=object)
        if key in SI_UNITS:
            si_unit, factor = SI_UNITS[key]
            m = si[keep]
            val = np.where(m, val * factor, val)
            units[m] = si_unit
        frames.append(pd.DataFrame({
            "patientunitstayid": patient.patientunitstayid.values[owners][keep],
            "labresultoffset": offsets[keep],
            "labname": name,
            "labresult": np.round(np.maximum(val, 0.01), 3),
            "labmeasurenamesystem": units,
        }))
    lab = pd.concat(frames, ignore_index=True).sort_values(["patientunitstayid", "labresultoffset"])
    lab.insert(0, "labid", np.arange(len(lab)) + 1)
    return lab.reset_index(drop=True)


def _vitals(patient, severity, cfg, rng) -> tuple[pd.DataFrame, pd.DataFrame]:
    n = len(patient)
    step = cfg.vital_interval_min
    horizon = np.minimum(patient.unitdischargeoffset.values, 2880)
    counts = (horizon // step).astype(int) + 1
    owners = np.repeat(np.arange(n), counts)
    offs = np.concatenate([np.arange(c) * step for c in counts]) + rng.integers(0, 5, owners.size)
    vp = {"vitalperiodicid": np.arange(owners.size) + 1,
          "patientunitstayid": patient.patientunitstayid.values[owners], "observationoffset": offs}
    stay_mean = {}
    for col, (mean, sd_b, sd_w, coef) in VITALS.items():
        stay_mean[col] = mean + coef * severity + rng.normal(0, sd_b, n)
        vals = stay_mean[col][owners] + rng.normal(0, sd_w, owners.size)
        vals = np.where(rng.random(owners.size) < 0.05, np.nan, vals)  # sporadic gaps
        vp[col] = np.round(vals, 1)
    vp["sao2"] = np.minimum(vp["sao2"], 100.0)
    arterial_line = rng.random(n) < 0.4
    for col in ("systemicsystolic", "systemicdiastolic", "systemicmean"):
        vp[col] = np.where(arterial_line[owners], vp[col], np.nan)
    vital_periodic = pd.DataFrame(vp)

    # Non-invasive BP every ~3 h for every stay.
    counts_a = (horizon // 180).astype(int) + 1
    owners_a = np.repeat(np.arange(n), counts_a)
    va = {"vitalaperiodicid": np.arange(owners_a.size) + 1,
          "patientunitstayid": patient.patientunitstayid.values[owners_a],
          "observationoffset": np.concatenate([np.arange(c) * 180 for c in counts_a])}
    for col, src in NONINVASIVE.items():
        sd_w = VITALS[src][2]
        va[col] = np.round(stay_mean[src][owners_a] + rng.normal(0, sd_w, owners_a.size), 0)
    return vital_periodic, pd.DataFrame(va)


def _diagnoses(patient, severity, n_hospitals, seed) -> pd.DataFrame:
    """Diagnosis entries for each stay. Hospitals differ in how many of their stays have any, as in eICU."""
    rng = np.random.default_rng([seed, 1])  # its own stream, so the other tables stay as they were
    shares, coefs = (np.array([d[i] for d in DIAGNOSES]) for i in (2, 3))
    odds = np.log(shares / (1 - shares)) + np.outer(severity, coefs)
    recorded = rng.random(len(patient)) < rng.uniform(0.7, 1.0, n_hospitals)[patient.hospitalid.values - 1]
    stays, entries = np.nonzero((rng.random(odds.shape) < _sigmoid(odds)) & recorded[:, None])
    first_day = np.minimum(patient.unitdischargeoffset.values[stays], 1440)
    return pd.DataFrame({
        "diagnosisid": np.arange(len(stays)) + 1,
        "patientunitstayid": patient.patientunitstayid.values[stays],
        "activeupondischarge": rng.random(len(stays)) < 0.6,
        "diagnosisoffset": (rng.random(len(stays)) * first_day).astype(int),
        "diagnosisstring": [DIAGNOSES[i][0] for i in entries],
        "icd9code": [DIAGNOSES[i][1] or None for i in entries],
        "diagnosispriority": rng.choice(["Primary", "Major", "Other"], len(stays), p=[0.3, 0.4, 0.3]),
    })


# ---------------------------------------------------------------- fault injection (experiment E8)
FAULTS = ("temp_fahrenheit", "creat_unit_mislabel", "local_lab_names", "label_drift")


def inject_fault(tables: dict[str, pd.DataFrame], hospitalid: int, fault: str) -> dict[str, pd.DataFrame]:
    """Return a copy of `tables` where one hospital has a realistic data fault."""
    t = {k: v.copy() for k, v in tables.items()}
    stays = t["patient"].loc[t["patient"].hospitalid == hospitalid, "patientunitstayid"]
    if fault == "temp_fahrenheit":  # unit drift with no unit column to flag it
        m = t["vitalPeriodic"].patientunitstayid.isin(stays)
        t["vitalPeriodic"].loc[m, "temperature"] = t["vitalPeriodic"].loc[m, "temperature"] * 9 / 5 + 32
    elif fault == "creat_unit_mislabel":  # values in umol/L, labelled mg/dL
        m = t["lab"].patientunitstayid.isin(stays) & (t["lab"].labname == "creatinine")
        mgdl = t["lab"].labmeasurenamesystem == "mg/dL"
        t["lab"].loc[m & mgdl, "labresult"] *= 88.42
        t["lab"].loc[m, "labmeasurenamesystem"] = "mg/dL"
    elif fault == "local_lab_names":  # site-specific names missing from the concept map
        m = t["lab"].patientunitstayid.isin(stays)
        t["lab"].loc[m, "labname"] = t["lab"].loc[m, "labname"].replace(
            {"lactate": "LACT-POC", "platelets x 1000": "PLT CT", "Hgb": "HGB (POC)"})
    elif fault == "label_drift":  # only ICU deaths recorded; ward deaths look alive
        p = t["patient"]
        m = p.patientunitstayid.isin(stays) & (p.hospitaldischargestatus == "Expired") & (
            p.unitdischargestatus == "Alive")
        p.loc[m, ["hospitaldischargestatus", "hospitaldischargelocation"]] = ["Alive", "Home"]
    else:
        raise ValueError(f"unknown fault {fault!r}; choose from {FAULTS}")
    return t


# ---------------------------------------------------------------- per-hospital files
EICU_FILES = ("hospital", "patient", "lab", "vitalPeriodic", "vitalAperiodic")
PER_STAY = ("lab", "vitalPeriodic", "vitalAperiodic", "diagnosis")  # a hospital can leave the last one out


def split_by_hospital(tables: dict[str, pd.DataFrame]) -> dict[int, dict[str, pd.DataFrame]]:
    """Partition tables so each hospital node only ever holds its own rows."""
    out = {}
    for hid in tables["hospital"].hospitalid:
        stays = set(tables["patient"].loc[tables["patient"].hospitalid == hid, "patientunitstayid"])
        out[int(hid)] = {
            "hospital": tables["hospital"][tables["hospital"].hospitalid == hid],
            "patient": tables["patient"][tables["patient"].hospitalid == hid],
            **{k: tables[k][tables[k].patientunitstayid.isin(stays)] for k in PER_STAY if k in tables},
        }
    return out


def write_eicu_tables(tables: dict[str, pd.DataFrame], outdir: str | pathlib.Path) -> None:
    outdir = pathlib.Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    for name in EICU_FILES + (("diagnosis",) if "diagnosis" in tables else ()):
        tables[name].to_csv(outdir / f"{name}.csv.gz", index=False)


def read_eicu_tables(indir: str | pathlib.Path) -> dict[str, pd.DataFrame]:
    """Read eICU-CRD (or demo, or this fixture) tables; column names are lower-cased."""
    indir = pathlib.Path(indir)
    out = {}
    for name in EICU_FILES + (("diagnosis",) if (indir / "diagnosis.csv.gz").exists() else ()):
        df = pd.read_csv(indir / f"{name}.csv.gz", low_memory=False)
        df.columns = [c.lower() for c in df.columns]
        out[name] = df
    return out
