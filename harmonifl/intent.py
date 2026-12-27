"""Suggest an aggregate from a short ICU cohort question, entirely offline.

The TF-IDF example matcher proposes a grouping. A separate check requires
agreement with explicit wording and site policy. Never execute a proposal
before the researcher accepts the interpretation. No patient rows are read.
"""
import re

from sklearn.feature_extraction.text import TfidfVectorizer

from .policy import Policy, PolicyRefusal
from .query import CountQuery

# Match one concept at a time. A long, similar example for three dimensions
# must not displace a two-dimensional request, and word order does not matter.
EXAMPLES = {
    "age_band": ["age", "age group", "age band"],
    "sex": ["sex", "recorded sex"],
    "died": ["mortality", "mortality outcome", "survival status", "survival"],
}
PHRASES = [(q, dim) for dim, questions in EXAMPLES.items() for q in questions]
VECTORS = TfidfVectorizer(ngram_range=(1, 2))
INDEX = VECTORS.fit_transform(q for q, _ in PHRASES)


def _match(phrase):
    scores = (INDEX @ VECTORS.transform([phrase]).T).toarray().ravel()
    idx = int(scores.argmax())
    return PHRASES[idx][1] if scores[idx] >= 0.45 else None


# A positive grammar constrains the statistical matcher. No unrecognised filter
# is removed to make the rest of a request fit an example.
COUNT = re.compile(
    r"(?:(?:how many|count|(?:total )?number of|total) (?:icu )?patients"
    r"(?: (?:are )?in the (?:icu )?cohort)?|(?:icu )?patient count)(?: by (.+))?"
)
AGE = re.compile(r"(?:(\d{1,3})(?: or (\d{1,3}))?[- ]year )?age(?: groups?| bands?)?")
CATEGORIES = {"sex": "sex", "mortality": "died", "mortality outcome": "died",
              "survival": "died", "survival status": "died"}
ORDER = ("age_band", "sex", "died")


def _requirements(text):
    match = COUNT.fullmatch(text)
    if not match:
        return None
    group = match[1]
    if not group:
        return (), ()
    dims, widths = set(), ()
    for part in group.split(" and "):
        age = AGE.fullmatch(part)
        if age or part == "exact age":
            dim = "age_band"
            widths = (1,) if not age else tuple(int(w) for w in age.groups() if w)
            if any(not 1 <= w <= 120 for w in widths):
                return None
            part = "age group"
        else:
            dim = CATEGORIES.get(part)
        if dim is None or dim in dims or _match(part) != dim:
            return None
        dims.add(dim)
    return tuple(d for d in ORDER if d in dims), widths


def _preview(query, widths):
    dims = query["group_by"]
    labels = {"age_band": "age", "sex": "recorded sex (male versus female or unknown)",
              "died": "hospital discharge outcome"}
    if not dims:
        why = "A single total answers this question. No patient attributes are needed."
    else:
        why = "Group only by " + " and ".join(labels[d] for d in dims) + "."
    if "age_band" in dims:
        width = query["age_band_years"]
        if widths:
            why += f" The widest acceptable age band is {width} year" + ("." if width == 1 else "s.")
        else:
            why += f" No width was specified. Confirm the proposed {width}-year bands."
    return {"decision": "preview", "query": query, "requires_confirmation": True,
            "reason": why + " Confirm the first-stay cohort and eligible sites before running.",
            "omitted_dimensions": [d for d in ORDER if d not in dims],
            "requested_widths": list(widths)}


def suggest(question: str, policy: Policy, *, epsilon=0.1, spent=0.0):
    """Return a preview only. Budget enforcement remains at the hospital."""
    from .policy import CountBudget

    try:
        CountBudget(policy, spent).spend(epsilon)
    except PolicyRefusal as exc:
        return {"decision": "refuse", "reason": exc.rule}
    text = " ".join(question.lower().strip().rstrip("?.").split())
    parsed = _requirements(text)
    if parsed is None:
        return {"decision": "clarify", "reason": "Confirm the cohort, filters and count requested."}
    dims, widths = parsed
    minimum = policy.min_age_band_years
    width = min(minimum, 120)
    if "age_band" in dims:
        # The coarsest expressly accepted width preserves the requested resolution.
        # Without one, propose a decade or the site's wider minimum for confirmation.
        width = max(widths) if widths else max(10, minimum)
        if width < minimum or width > 120:
            return {"decision": "clarify", "reason": "The requested bands conflict with site policy. "
                    f"Confirm an allowed grouping (minimum {minimum} years) or request a total."}
    q = CountQuery(group_by=dims, age_band_years=width, epsilon=epsilon)
    return _preview(q.to_dict(), widths)


def network_preview(question, network, epsilon=0.1, ledger_path=None):
    """Plan one common grouping across participating sites. No database connections."""
    from .ledger import Ledger
    from .network import load_registry
    from .policy import CountBudget, load_policies

    ids = [str(n.hospital_id) for n in load_registry(network)]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Expected a nonempty network with distinct hospitals")
    policies = load_policies(network / "policies", ids)
    path = ledger_path or network.parent / "ledger.jsonl"
    if ledger_path is not None and not path.is_file():
        raise FileNotFoundError("Specified ledger does not exist")
    ledger = Ledger(path, read_only=True) if path.exists() else None
    plans, refused = [], {}
    for hospital, policy in policies.items():
        spent = CountBudget.from_ledger(policy, ledger, hospital).spent if ledger else 0.0
        decision = suggest(question, policy, epsilon=epsilon, spent=spent)
        if decision["decision"] == "clarify":
            return decision
        if decision["decision"] == "refuse":
            refused[hospital] = decision["reason"]
        else:
            plans.append(decision)
    scope = {"eligible_sites": len(plans), "refusals": refused,
             "budget_source": "existing ledger" if ledger else "no prior ledger found"}
    if not plans:
        return {"decision": "refuse", **scope}
    query = plans[0]["query"].copy()
    if "age_band" in query["group_by"]:
        query["age_band_years"] = max(plan["query"]["age_band_years"] for plan in plans)
    return {**_preview(query, plans[0]["requested_widths"]), **scope}
