"""Suggest the least detailed count that answers a question about the ICU cohort, entirely offline.

Fixed rules read the question. Every word has to be understood: if the question holds a condition
the data can't show, the response is to ask, and the condition is never dropped. Never run a
proposal before the researcher accepts it. No patient rows are read.
"""
import math
import re
from dataclasses import dataclass, replace
from functools import cache

from .cohort import CohortSpec
from .policy import Policy, PolicyRefusal
from .query import CountQuery

ORDER = ("age_band", "sex", "died")
OLDEST_AGE = 90  # eICU records every age over 89 as 90

ONES = dict(zip("one two three four five six seven eight nine".split(), range(1, 10)))
TEENS = dict(zip("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(),
                 range(10, 20)))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
DECADES = {word[:-1] + "ies": n for word, n in TENS.items()}
SHORT = {"yr": "year", "yrs": "years", "hr": "hour", "hrs": "hours"}
HOURS = {"hour": 1, "day": 24, "week": 168}

N = r"\b(\d+)"  # a whole number: the 50 in "I50", a diagnosis code, is not one
AGED = r"(?:\baged? |\bages |\bthe age of )?\b"
YEARS = r"(?: ?years?)?(?: of age| olds?| age)?"
NOT_AGE = r"(?! ?(?:\d|hours?|days?|weeks?|months?|patients?|people|men|women|deaths?|times)\b)"
ONE = r"(?<!per )(?<!each )(?<!every )(?<!by )"  # "died in hospital" is an outcome, "per hospital" is a split
ICU = r"(?:icu|intensive care)(?: units?)?"
PATIENTS = r"\b(?:patients?|people|persons?|individuals?|adults?)\b"
SEX = r"\b(?:sex(?:es)?|genders?|females?|males?|women|woman|men|man)\b"
DEATH = (rf"\b(?:(?:in )?{ONE}hospital )?(?:did not |do not |non )?(?:die[sd]?|dead|deaths?|deceased|expired|mortality|"
         r"surviv\w+|(?:discharged )?alive|outcomes?|vital status)\b(?: status| outcomes?)?"
         r"(?: in (?:the )?hospital| to discharge)?")
ICU_DEATH = rf"(?:die[sd]?|deaths?|mortality)(?: were| are| there)* in (?:the |an )?{ICU}|{ICU} (?:deaths?|mortality)"
COUNTING = (r"how many|\b(?:number|counts?|tally|total|amount|rates?|proportion|percent(?:age)?|share|fraction|"
            r"ratio|split|breakdown|distribution|compare|likely|often|common|by|per|more|most)\b")
COMPARING = r"\b(?:than|compared?|vs|versus|likely|often|common|most|ratio|differences?)\b"
SHARE = rf"\b(?:proportion|percent(?:age)?|share|fraction)\b|{COMPARING}"
PART = r"\b(?:proportion|percent(?:age)?|share|fraction|likely|often|common)\b"
# "the share of patients over 80 who died" is a share of the older patients only. An x is a word nobody knows.
OF_SOME = (rf"\bof (?:(?:the|all|male|female|(?:in the )?{ICU}|patients|people|men|women|adults|aged|ages?|"
           r"who are|who were|x) )*")
OF_OLDER = OF_SOME + r"(?:at least|over|above|older than|more than|from|not? younger than|\d)"
OF_LONG_STAYS = OF_SOME + r"(?:who (?:stayed|spent|were in)|with|whose)\b"
UNFINISHED = r"\b(?:and|or|by|per|with|of|than|between|for|what)$"  # "and of what?" asks for a cause
# These words don't change which counts are needed.
FILLER = set("""a an the of in on to for as with and or is are was were be been have has had do does did there that who
whom whose which what how many much me my us we i please can could would tell give get let know show find look out provide
calculate compute count counts tally report determine number numbers total overall amount by per each every among between
across into split broken down grouped all only compare compared vs versus than more most less fewer rate rates proportion
percentage percent share fraction ratio likely often common difference differences distribution breakdown it they their
our this these recorded cohort data dataset still""".split())


@dataclass(frozen=True)
class Reading:
    """What a question asks for. `widths` are acceptable age bands, empty if the question leaves them open."""
    splits: tuple[str, ...] = ()
    widths: tuple[int, ...] = ()
    min_age: int = CohortSpec.min_age
    min_hours: int = CohortSpec.min_icu_hours


@dataclass(frozen=True)
class Parsed:
    """What the rules found in a question. `reading` is None unless they understood all of it."""
    reading: Reading | None
    unknown: tuple[str, ...]  # words the rules don't know
    limits: frozenset[tuple]  # ages from the first number up to, but not including, the second
    splits: frozenset[str]  # groups the question mentions
    divides: bool  # the limits split everyone into groups, instead of picking out patients


def normalise(question: str) -> str:
    """Lower case, no punctuation, and numbers as digits: sixty-five is 65, in their sixties is 60s."""
    text = question.lower()
    for sign, words in ((">=", " at least "), ("\u2265", " at least "), ("<=", " at most "), ("\u2264", " at most "),
                        ("<", " under "), (">", " over "), ("%", " percent ")):
        text = text.replace(sign, words)
    text = re.sub(r"(\d+)\s*[-\u2013]\s*(\d+)", r"\1 to \2", text)
    text = re.sub(r"\b(over|under)[- ](\d+)s\b", r"\1 \2", text)  # the over-75s
    out = []
    for word in re.sub(r"[^a-z0-9+ ]", " ", text).split():
        if word in ONES and out and out[-1] in map(str, TENS.values()):
            out[-1] = str(int(out[-1]) + ONES[word])
        elif word in DECADES:
            out.append(f"{DECADES[word]}s")
        else:
            out.append(str({**ONES, **TEENS, **TENS, **SHORT}.get(word, word)))
    return " ".join(out)


def _share_within(some, text):
    """Whether a share is of `some` patients, and the rest of the text says which of them count, such as "who died"."""
    rest, found = re.subn(some, " ", text)
    return bool(found and re.search(rf"{SEX}|{DEATH}|\bx\b", rest))


def read(question: str) -> Reading | None:
    """What the question asks for, or None if any part of it was not understood."""
    return parse(question).reading


def parse(question: str) -> Parsed:
    """Find every limit and group the rules know, and every word they don't."""
    text = whole = normalise(question)
    limits, widths, hours = [], [], []

    def take(pattern, use=lambda *groups: None):
        """Remove every match, so that only words nobody understood are left at the end."""
        nonlocal text

        def found(match):
            use(*[int(g) if g.isdigit() else g for g in match.groups() if g])
            return " | "

        text, times = re.subn(pattern, found, text)
        text = " ".join(text.split())
        return times

    unclear = (not re.search(COUNTING, whole) or re.search(UNFINISHED, whole)
               or not re.search(rf"{PATIENTS}|{SEX}|{DEATH}|\bcohort\b", whole)  # counts something else, such as stays
               or re.search(ICU_DEATH, whole))  # the data knows deaths in hospital, not deaths in the ICU itself
    # Time in the ICU. Time in hospital is something else, so it is never read.
    if re.search(rf"\b(?:in|{ICU}) (?:the |an )?(?:{ICU}|stays?)\b", whole):
        def stay(number, unit):
            hours.append(number * HOURS[unit])

        take(rf"\b(?:for )?(?:at least|more than|over|longer than) {N} (hour|day|week)s?\b", stay)
        take(rf"\b(?:for )?{N} (hour|day|week)s? or (?:more|longer)\b", stay)
        if hours:
            take(rf"\b(?:stay(?:s|ed)?|spent|spend|lasted|lasting|were|was)(?: of| for)? (?=in (?:the |an )?{ICU}|\|)"
                 rf"|{ICU} stays?\b(?: of)?|\b(?:first|lasted|lasting)\b")
    take(rf"\bin (?:the |an )?{ICU}(?: cohort)?|{ONE}\b{ICU} (?={PATIENTS}|cohort)")
    # Ages.
    take(rf"{N}(?: or {N})? ?year (?:wide )?(?:age )?(?:bands?|groups?|brackets?|ranges?)",
         lambda *w: widths.append(w))
    take(r"\bexact ages?\b", lambda: widths.append((1,)))
    take(r"\bdecades?(?: of (?:age|life))?\b", lambda: widths.append((10,)))
    take(rf"(?:\bin (?:their|the) )?{N}s\b", lambda a: limits.append((a, a + 10)))
    take(rf"{AGED}(?:over|above|older than) {N}{YEARS} (?:and|but) (?:under|below|younger than) {N}{YEARS}{NOT_AGE}",
         lambda a, b: limits.extend([(a + 1, b)] if a + 1 < b else [(a + 1, None), (None, b)]))
    take(rf"{AGED}(?:between {N}{YEARS} and|(?:between |from )?{N}{YEARS} (?:to|through)) {N}{YEARS}",
         lambda a, b: limits.append((a, b + 1)))
    take(rf"{AGED}(?:{N}{YEARS} (?:or|and) (?:older|over|above|up)\b|{N} ?(?:\+|plus\b)|"
         rf"(?:at least|from|not? younger than|not under) {N}{YEARS}{NOT_AGE})",
         lambda a: limits.append((a, None)))
    take(rf"{AGED}(?:{N}{YEARS} (?:or|and) (?:younger|under|below)\b|"
         rf"(?:at most|up to|not? older than|not over) {N}{YEARS}{NOT_AGE})",
         lambda a: limits.append((None, a + 1)))
    take(rf"{AGED}(?:under|below|less than|younger than) (?:the age of |age )?{N}{YEARS}{NOT_AGE}",
         lambda a: limits.append((None, a)))
    take(rf"{AGED}(?:over|above|more than|older than) (?:the age of |age )?{N}{YEARS}{NOT_AGE}",
         lambda a: limits.append((a + 1, None)))
    ages = take(r"\bages?\b(?: (?:groups?|bands?|brackets?|ranges?))?")
    splits = {name for name, pattern in (("sex", SEX), ("died", DEATH)) if take(pattern)}
    take(PATIENTS)

    unknown = tuple(word for word in dict.fromkeys(re.findall(r"[a-z0-9+]+", text)) if word not in FILLER)
    limits = frozenset(limits)  # "men over 65 and women over 65" has one limit, not two
    # One lower limit picks out patients. Next to other groups, or for a share of everyone, it divides them.
    plain = re.sub(rf"\b(?:{'|'.join(map(re.escape, unknown)) or '$^'})\b", "x", whole)  # "of the folks over 80"
    divides = len(limits) > 1 or bool(limits and re.search(SHARE, text) and not _share_within(OF_OLDER, plain))
    asked = Parsed(None, unknown, limits, frozenset(splits | {"age_band"} if ages or widths else splits), divides)
    if unclear or unknown or re.search(r"\bby\b[ |]*\bor\b", text) or max(len(hours), len(widths), ages) > 1:
        return asked
    edges = {high for _, high in limits if high}
    lows = {low for low, _ in limits if low and low != CohortSpec.min_age}  # every patient is at least that old
    # The cohort holds adults, and the oldest age recorded stands for everyone above it.
    if any(not CohortSpec.min_age < age <= OLDEST_AGE for age in edges | lows) or any(
            low and high and low >= high for low, high in limits):
        return asked
    if divides:
        edges, lows = edges | lows, set()
    if edges or widths:  # the widest band with an edge at every age where the question splits people
        widths = tuple(math.gcd(*edges, width) for width in (widths[0] if widths else (0,)))
    if edges or widths or ages:
        splits.add("age_band")
    if re.search(COMPARING, text) and not splits - {"died"}:
        return asked  # compares, but not two groups the data can tell apart
    # A share needs everyone it is a share of. One number can't show that, and neither can a table of long stays only.
    if re.search(PART, text) and (not splits or hours and not _share_within(OF_LONG_STAYS, whole)):
        return asked
    return replace(asked, reading=Reading(
        tuple(d for d in ORDER if d in splits), tuple(widths), max(lows, default=CohortSpec.min_age),
        hours[0] if hours else CohortSpec.min_icu_hours))


def _preview(query, widths, read_as=None):
    dims, cohort = query["group_by"], query["cohort"]
    labels = {"age_band": "age", "sex": "recorded sex (male versus female or unknown)",
              "died": "hospital discharge outcome"}
    if not dims:
        why = "A single total answers this question. No patient attributes are needed."
    else:
        why = "Group only by " + " and ".join(labels[d] for d in dims) + "."
    if "age_band" in dims:
        width = query["age_band_years"]
        if widths:
            why += f" The widest age band that answers it is {width} year" + ("." if width == 1 else "s.")
        else:
            why += f" No width was specified. Confirm the proposed {width}-year bands."
    if cohort["min_age"] != CohortSpec.min_age:
        why += f" Count only patients aged {cohort['min_age']} or older."
    if cohort["min_icu_hours"] != CohortSpec.min_icu_hours:
        why += f" Count only ICU stays of at least {cohort['min_icu_hours']} hours."
    reworded = {}
    if read_as:
        reworded["read_as"] = read_as
        why = f'A language model reworded the question as "{read_as}" Check that it asks the same thing. {why}'
    return {"decision": "preview", "query": query, "requires_confirmation": True, **reworded,
            "reason": why + " Confirm the first-stay cohort and eligible sites before running.",
            "omitted_dimensions": [d for d in ORDER if d not in dims],
            "requested_widths": list(widths)}


def suggest(question: str, policy: Policy, *, epsilon=0.1, spent=0.0, reword=None):
    """Return a preview only. Budget enforcement remains at the hospital.

    `reword` gets a question the rules can't read, and returns one they can or None. See reworder.py.
    """
    from .policy import CountBudget

    try:
        CountBudget(policy, spent).spend(epsilon)
    except PolicyRefusal as exc:
        return {"decision": "refuse", "reason": exc.rule}
    asked = parse(question)
    read_as = reword(question) if reword and asked.reading is None else None
    reading = read(read_as) if read_as else asked.reading
    if reading is None:
        missed = f"Not understood: {', '.join(asked.unknown)}. " if asked.unknown else ""
        return {"decision": "clarify", "reason": missed + "The data has each patient's age, sex, death in hospital and "
                "time in the ICU. Confirm the cohort, filters and count requested."}
    minimum = policy.min_age_band_years
    width = min(minimum, 120)
    if "age_band" in reading.splits:
        # The coarsest accepted width preserves the requested resolution.
        # Without one, propose a decade or the site's wider minimum for confirmation.
        width = max(reading.widths) if reading.widths else max(10, minimum)
        if width < minimum or width > 120:
            return {"decision": "clarify", "reason": "The requested bands conflict with site policy. "
                    f"Confirm an allowed grouping (minimum {minimum} years) or request a total."}
    q = CountQuery(group_by=reading.splits, age_band_years=width, epsilon=epsilon,
                   cohort=CohortSpec(min_age=reading.min_age, min_icu_hours=reading.min_hours))
    return _preview(q.to_dict(), reading.widths, read_as)


def network_preview(question, network, epsilon=0.1, ledger_path=None, reword=None):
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
    reword = cache(reword) if reword else None  # one wording for every hospital
    for hospital, policy in policies.items():
        spent = CountBudget.from_ledger(policy, ledger, hospital).spent if ledger else 0.0
        decision = suggest(question, policy, epsilon=epsilon, spent=spent, reword=reword)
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
    return {**_preview(query, plans[0]["requested_widths"], plans[0].get("read_as")), **scope}
