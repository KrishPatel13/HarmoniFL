"""The 16 diagnoses a count can ask about, and which of a hospital's own diagnosis entries belong to each.

Every group is broad and has a name people use in questions. Narrower diagnoses are left out on purpose: few
hospitals have enough patients with one of them to show a count. The code lists start from AHRQ's public
categories. docs/06-harmonisation.md explains where they differ, and no clinician has reviewed them yet.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Diagnosis:
    key: str
    snomed: str  # SNOMED CT code and name of the concept that stands for the whole group
    name: str
    icd9: str  # first characters of the ICD-9-CM codes that belong to the group, then the same for ICD-10-CM
    icd10: str
    headings: tuple[str, ...] = ()  # eICU often records these without a code
    codes: tuple[str, ...] = field(init=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self, "codes", tuple(f"{self.icd9} {self.icd10}".replace(".", "").split()))

    @property
    def label(self) -> str:
        return "COPD" if self.key == "copd" else self.key.replace("_", " ")


DIAGNOSES = {d.key: d for d in (
    Diagnosis("sepsis", "91302008", "Sepsis",
              "003.1 020.2 022.3 036.2 038 054.5 449 785.52 995.91 995.92 998.02",
              "A02.1 A20.7 A22.7 A26.7 A32.7 A39.2 A39.3 A39.4 A40 A41 A42.7 A54.86 B00.7 B37.7 I76 R65.2 T81.12 "
              "T81.44"),
    Diagnosis("pneumonia", "233604007", "Pneumonia",
              "003.22 020.3 020.4 020.5 021.2 022.1 031.0 039.1 052.1 055.1 073.0 083.0 112.4 114.0 114.4 114.5 "
              "115.05 115.15 115.95 130.4 136.3 480 481 482 483 484 485 486 487.0 488.01 488.11 488.81 507.0 517.1 "
              "997.31",
              "A01.03 A02.22 A20.2 A21.2 A22.1 A31.0 A37.01 A37.11 A37.81 A37.91 A43.0 A48.1 A50.04 A52.72 A54.84 "
              "B01.2 B05.2 B06.81 B25.0 B37.1 B38.0 B38.1 B38.2 B39.0 B39.1 B39.2 B58.3 B59 B77.81 J09.X1 J10.0 "
              "J11.0 J12 J13 J14 J15 J16 J17 J18 J69.0 J85.1 J95.851"),
    Diagnosis("respiratory_failure", "409622000", "Respiratory failure",
              "518.5 518.81 518.82 518.83 518.84 799.1", "J80 J95.82 J96 R09.2",
              ("pulmonary|respiratory failure",)),
    Diagnosis("copd", "13645005", "Chronic obstructive pulmonary disease",
              "491 492 493.2 496", "J41 J42 J43 J44"),
    Diagnosis("shock", "27942005", "Shock",
              "785.5 958.4 998.0", "R57 R65.21 T79.4 T81.1"),
    Diagnosis("heart_failure", "84114007", "Heart failure",
              "398.91 402.01 402.11 402.91 404.01 404.03 404.11 404.13 404.91 404.93 428",
              "I09.81 I11.0 I13.0 I13.2 I50 I97.13",
              ("cardiovascular|ventricular disorders|congestive heart failure",
               "cardiovascular|valvular disease|valvular insufficiency|with CHF")),
    Diagnosis("heart_attack", "57054005", "Acute myocardial infarction", "410", "I21 I22"),
    Diagnosis("coronary_artery_disease", "414545008", "Ischemic heart disease",
              "410 411 412 413 414.0 414.2 414.3 414.4 414.8 414.9 V45.81 V45.82",
              "I20 I21 I22 I23 I24 I25.1 I25.2 I25.5 I25.6 I25.7 I25.8 I25.9 Z95.1 Z95.5 Z98.61",
              ("cardiovascular|chest pain / ASHD|coronary artery disease",
               "cardiovascular|chest pain / ASHD|acute coronary syndrome",
               "cardiovascular|cardiac surgery|CABG", "cardiovascular|cardiac surgery|s/p CABG")),
    Diagnosis("arrhythmia", "698247007", "Cardiac arrhythmia",
              "427.0 427.1 427.2 427.3 427.4 427.6 427.8 427.9", "I47 I48 I49 R00.1",
              ("cardiovascular|arrhythmias|bradycardia",)),
    Diagnosis("hypertension", "38341003", "Hypertensive disorder, systemic arterial",
              "401 402 403 404 405 437.2", "H35.03 I10 I11 I12 I13 I15 I16 I1A I67.4 I97.3"),
    Diagnosis("stroke", "230690007", "Cerebrovascular accident",
              "346.6 430 431 432 433.01 433.11 433.21 433.31 433.81 433.91 434 436",
              "G43.6 I60 I61 I62 I63 I97.81 I97.82"),
    Diagnosis("acute_kidney_injury", "14669001", "Acute kidney injury", "584", "N17"),
    Diagnosis("chronic_kidney_disease", "709044004", "Chronic kidney disease",
              "285.21 403 404 585", "D63.1 E08.22 E09.22 E10.22 E11.22 E13.22 I12 I13 N18"),
    Diagnosis("diabetes", "73211009", "Diabetes mellitus",
              "249 250", "E08 E09 E10 E11 E13",
              ("endocrine|glucose metabolism|diabetes mellitus",
               "endocrine|glucose metabolism|hyperosmolar nonketotic coma",
               "infectious diseases|skin, bone and joint infections|diabetic foot infection")),
    Diagnosis("gastrointestinal_bleeding", "74474003", "Gastrointestinal hemorrhage",
              "456.0 456.20 530.21 530.7 530.82 531.0 531.2 531.4 531.6 532.0 532.2 532.4 532.6 533.0 533.2 533.4 "
              "533.6 534.0 534.2 534.4 534.6 535.01 535.11 535.21 535.31 535.41 535.51 535.61 535.71 537.83 537.84 "
              "562.02 562.03 562.12 562.13 569.3 569.85 569.86 578",
              "I85.01 I85.11 K20.81 K20.91 K21.01 K22.11 K22.6 K25.0 K25.2 K25.4 K25.6 K26.0 K26.2 K26.4 K26.6 K27.0 "
              "K27.2 K27.4 K27.6 K28.0 K28.2 K28.4 K28.6 K29.01 K29.21 K29.31 K29.41 K29.51 K29.61 K29.71 K29.81 "
              "K29.91 K31.811 K31.82 K50.011 K50.111 K50.811 K50.911 K51.011 K51.211 K51.311 K51.411 K51.511 K51.811 "
              "K51.911 K55.21 K57.01 K57.11 K57.13 K57.21 K57.31 K57.33 K57.41 K57.51 K57.53 K57.81 K57.91 K57.93 "
              "K62.5 K92.0 K92.1 K92.2",
              ("gastrointestinal|post-GI surgery|s/p surgery for GI bleeding",)),
    Diagnosis("liver_disease", "235856003", "Disease of liver",
              "070 570 571 572 573", "B15 B16 B17 B18 B19 K70 K71 K72 K73 K74 K75 K76 K77"),
)}
BY_SNOMED = {d.snomed: d for d in DIAGNOSES.values()}


def groups_of(codes: str, heading: str) -> tuple[str, ...]:
    """Every group an entry belongs to. `codes` are ICD codes joined by commas, such as "785.52, R65.21".

    The codes decide. Only an entry without any is placed by its eICU heading, unless it is just suspected.
    """
    codes = [code.strip().replace(".", "") for code in codes.split(",") if code.strip()]
    if codes:
        return tuple(key for key, d in DIAGNOSES.items() if any(code.startswith(d.codes) for code in codes))
    if "suspected" in heading:
        return ()
    return tuple(key for key, d in DIAGNOSES.items() if heading.startswith(d.headings))
