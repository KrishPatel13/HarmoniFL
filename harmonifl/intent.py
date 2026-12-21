"""Suggest an aggregate from a short ICU cohort question, entirely offline.

The TF-IDF example matcher proposes a grouping. A separate check requires
agreement with explicit wording and site policy. Never execute a proposal
before the researcher accepts the interpretation. No patient rows are read.
"""
import re

from sklearn.feature_extraction.text import TfidfVectorizer

from .policy import Policy, PolicyRefusal
from .query import CountQuery

EXAMPLES = {
    (): ["how many patients are in the icu cohort", "total number of patients", "count ICU patients"],
    ("age_band",): ["count patients by age group", "how many patients by age band"],
    ("sex",): ["count patients by sex", "number of patients by sex"],
    ("died",): ["count patients by survival status", "how many patients by mortality outcome"],
    ("age_band", "sex"): ["patient count by age and sex", "count patients by sex and age group"],
}
PHRASES = [(q, dims) for dims, questions in EXAMPLES.items() for q in questions]
VECTORS = TfidfVectorizer(ngram_range=(1, 2))
INDEX = VECTORS.fit_transform(q for q, _ in PHRASES)
GROUPS = {"age_band": r"\bage\b", "sex": r"\bsex\b", "died": r"\b(mortality|survival)\b"}


def suggest(question: str, policy: Policy, *, epsilon=0.1, spent=0.0):
    """Return a preview only. Budget enforcement remains at the hospital."""
    from .policy import CountBudget

    try:
        CountBudget(policy, spent).spend(epsilon)
    except PolicyRefusal as exc:
        return {"decision": "refuse", "reason": exc.rule}
    text = question.lower().strip().rstrip("?.")
    # A diagnosis, interval or restriction cannot be silently dropped.
    allowed = set(VECTORS.get_feature_names_out()) | {"the", "a", "of", "icu", "in", "and", "are", "how"}
    words = re.findall(r"[a-z]+", text)
    if (not re.fullmatch(r"[a-z ]+", text) or set(words) - allowed or
            not re.search(r"\b(how many|count|number|total)\b", text)):
        return {"decision": "clarify", "reason": "Confirm the cohort, filters and count requested."}
    scores = (INDEX @ VECTORS.transform([text]).T).toarray().ravel()
    idx = int(scores.argmax())
    dims = PHRASES[idx][1]
    explicit = tuple(k for k, pattern in GROUPS.items() if re.search(pattern, text))
    if (scores[idx] < 0.45 or dims != explicit or ("by" in words) != bool(dims)
            or not {"patients", "patient"}.intersection(words)):
        return {"decision": "clarify", "reason": "Which groups, if any, should the count distinguish?"}
    q = CountQuery(group_by=dims, age_band_years=policy.min_age_band_years, epsilon=epsilon)
    return {"decision": "preview", "query": q.to_dict(), "requires_confirmation": True,
            "reason": "Only the requested grouping is included. Confirm the site age width and first-stay cohort."}
