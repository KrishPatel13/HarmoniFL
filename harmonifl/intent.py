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
from .diagnoses import DIAGNOSES
from .policy import Policy, PolicyRefusal
from .query import DIAGNOSIS_WARNING, CountQuery

ORDER = ("age_band", "sex", "died", "diagnosis")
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
PATIENTS = r"\b(?:patients?|people|persons?|individuals?|adults?|those)\b"
SEXES = r"\b(?:sex(?:es)?|genders?)\b"
SEX = rf"{SEXES}|\b(?:females?|males?|women|woman|men|man)\b"
DEATH = (rf"\b(?:(?:in )?{ONE}hospital )?(?:did not |do not |non |still )?(?:die[sd]?|dead|deaths?|deceased|expired|"
         r"mortality|surviv\w+|(?:discharged )?alive|outcomes?|vital status)\b(?: status| outcomes?)?"
         r"(?: in (?:the )?hospital| to discharge)?")
ICU_DEATH = (rf"(?:die[sd]?|dead|deaths?|deceased|expired|mortality)(?: were| are| there)* in (?:the |an )?{ICU}|"
             rf"{ICU} (?:deaths?|mortality)|{ICU}\b.*\b(?:die[sd]?|expired) there\b")
# What people call each diagnosis. A narrower one, such as "septic shock" or "type 2 diabetes", leaves a word over.
NAMES = {
    "sepsis": r"sepsis|septic(?! shock)|septica?emia",
    "pneumonia": r"pneumonia",
    "respiratory_failure": r"respiratory failure",
    "copd": r"copd|chronic obstructive (?:pulmonary|lung) disease",
    "shock": r"shock",
    "heart_failure": r"(?:congestive )?heart failure|cardiac failure|chf",
    "heart_attack": r"heart attacks?|(?:acute )?(?:myocardial infarctions?|mi)|ami",
    "coronary_artery_disease": r"coronary (?:artery|heart) disease|ischa?emic heart disease|cad",
    "arrhythmia": r"(?:cardiac |heart )?(?:arr|dysr)hythmias?",
    "hypertension": r"hypertension|hypertensive|high blood pressure|htn",
    "stroke": r"strokes?|cerebrovascular accidents?|cva",
    "acute_kidney_injury": r"acute (?:kidney injury|(?:kidney|renal) failure)|aki",
    "chronic_kidney_disease": r"chronic (?:kidney|renal) (?:disease|failure|insufficiency)|ckd",
    "diabetes": r"diabetes(?: mellitus)?|diabetic",
    "gastrointestinal_bleeding": r"(?:gi|gastrointestinal) (?:bleed(?:s|ing)?|ha?emorrhages?)",
    "liver_disease": r"(?:liver|hepatic) disease",
}
COUNTING = (r"how many|\b(?:number|counts?|tally|total|amount|rates?|proportion|percent(?:age)?|share|fraction|"
            r"prevalence|ratio|split|breakdown|distribution|compare|likely|often|common|by|per|more|most|higher|lower|"
            r"mortality|survival)\b")
COMPARING = (r"\b(?:than|compared?|vs|versus|(?<!how )(?:likely|often|common)|most|higher|lower|ratio|"
             r"differences?)\b")
PART = r"\b(?:proportion|percent(?:age)?|share|fraction|prevalence|likely|often|common|rates?)\b"
UNFINISHED = r"\b(?:and|or|by|per|with|of|than|between|for|what)$"  # "and of what?" asks for a cause
# These words don't change which counts are needed.
FILLER = set("""a an the of in on to for as with and or is are was were be been have has had do does did there that
who whom whose which what how many much me my us we i please can could would tell give get let know show find look out
provide calculate compute count counts tally report determine number numbers total overall amount by per each every
among between across into split broken down grouped all only compare compared vs versus than more most less fewer
higher lower rate rates proportion percentage percent share fraction prevalence ratio likely often common difference
differences distribution breakdown it they their our this these recorded cohort data dataset""".split())

# While it reads, the parser puts these marks in the question, in capitals:
#   PEOPLE, WOMEN and MEN; SEXES for "sex"; DIED for "survived"; DEATHS for "mortality"; AGES for "age group";
#   and the limits: AGE for "over 65", STAY for "at least 3 days", ILL for "sepsis". An x is a word it doesn't know.
WHO = r"(?:PEOPLE|WOMEN|MEN|DEATHS)"
GROUP = r"(?:SEXES|WOMEN|MEN|AGES|DEATHS|DIED|ILL)"
BY = (rf"\b(?:by|per|across|which|(?:for|in|within) (?:each|every)) {GROUP}"
      rf"(?: (?:and by|and|by) {GROUP}| (?:SEXES|AGES|DEATHS|ILL)\b)*\b")
VERB = r"(?:are|were|is|was|had|have|has|do|does|did|DIED|STAY)\b"
JOIN = r"(?:and|or|than|to|with|vs|versus|compared to|compared with)"
# Words that start another count
HEAD = (r"(?:how many|(?:what )?(?:share|percent(?:age)?|proportion|fraction)|"
        r"(?:numbers?|counts?|totals?|rates?|prevalence) (?:of|who))\b")
NEXT = (rf"\b(?:and |plus )?(?<!what )(?={HEAD})|(?<=\bDEATHS) (?=(?:PEOPLE|WOMEN|MEN)\b)|"
        r"\b(?:than|vs|versus|plus|compared? (?:to|with)|(?:total|overall) and|and (?:in )?(?:total|overall))\b|"
        rf"\b(?:to|with|and) (?=(?:(?:in|for|among|of) )?(?:ILL )?{WHO}\b)")
# "deaths in women over 80, patients with sepsis and men"
LISTED = (r"\b((?:PEOPLE|WOMEN|MEN) (?:(?:(?:with|whose) )?(?:AGE|ILL|STAY) )*)"
          r"(?=(?:(?:AGE|ILL) )*(?:PEOPLE|WOMEN|MEN)\b)")
# "The share of patients over 80 who died" is a share of the older patients only, and so is "the prevalence of sepsis
# among patients over 80".
SOME = (rf"((?:(?:who (?:(?:are|were|had|have|with) )*|with |whose )?(?:{WHO}|AGE|ILL|x) |"
        r"(?:who|with|whose) (?:STAY|DIED) )+)")
AMONG = (r"\b(?:(?:(?:prevalence|rates?) of|common (?:is|was)) ILL (?:PEOPLE )?(?:among|in|for)|"
         r"x rates? (?:among|in|for)|(?:share|percent(?:age)?|proportion|fraction) (?:DIED (?:among|in)|"
         r"of (?:(?:PEOPLE|WOMEN|MEN|AGE|ILL|DIED|who|with|had|have|are|were) )+among)) "
         rf"{SOME}$")
# Not everyone with the diagnosis: a cause of death, a number of events, that illness alone, or an unknown word in
# front, as in "severe sepsis", "a history of stroke" and "admitted with pneumonia". "Folks with sepsis" is fine.
NARROWER = (rf"\b(?:(?:DEATHS|DIED) of|from) ILL\b(?! {WHO})|(?<!with )(?<!had )\bILL DEATHS\b|"
            rf"\b(?:how many|(?:numbers?|counts?) of) ILL\b(?! {WHO}| x)|\bonly (?:had |have |with )?ILL\b(?! {WHO})|"
            rf"\bILL only\b|\bx ILL\b|\bx (?:of|to|by|for|on|from) ILL\b(?! {WHO})|"
            r"(?:\b(?:PEOPLE|WOMEN|MEN|AGE|STAY|DIED|DEATHS|x|who|and|or)|"
            r"\b\w+ (?:are|were|is|was|had|have|been)) x with ILL\b")


@dataclass(frozen=True)
class Reading:
    """What a question asks for. `widths` are acceptable age bands, empty if the question leaves them open."""
    splits: tuple[str, ...] = ()
    widths: tuple[int, ...] = ()
    min_age: int = CohortSpec.min_age
    min_hours: int = CohortSpec.min_icu_hours
    diagnosis: str | None = None  # only patients with it, unless the splits put them next to everyone else


@dataclass(frozen=True)
class Parsed:
    """What the rules found in a question. `reading` is None unless they understood all of it."""
    reading: Reading | None
    unknown: tuple[str, ...]  # words the rules don't know
    limits: frozenset[tuple]  # ages from the first number up to, but not including, the second
    splits: frozenset[str]  # groups the question mentions
    divides: bool  # the limits split everyone into groups, instead of picking out patients
    diagnoses: frozenset[str]
    narrower: bool  # it may ask for only some of the patients with the diagnosis, as in "severe sepsis"


def normalise(question: str) -> str:
    """Lower case, no punctuation, and numbers as digits: sixty-five is 65, in their sixties is 60s."""
    text = question.lower()
    for sign, words in ((">=", " at least "), ("\u2265", " at least "), ("<=", " at most "), ("\u2264", " at most "),
                        ("<", " under "), (">", " over "), ("%", " percent ")):
        text = text.replace(sign, words)
    text = re.sub(r"(\d+)\s*[-\u2013]\s*(\d+)", r"\1 to \2", text)
    text = re.sub(r"\b(over|under)[- ](\d+)s\b", r"\1 \2", text)  # the over-75s
    text = re.sub(r"\b((?:wo)?men), (?=patients\b)", r"\1 and ", text)  # not "men patients", as in "male patients"
    out = []
    for word in re.sub(r"[^a-z0-9+ ]", " ", text).split():
        if word in ONES and out and out[-1] in map(str, TENS.values()):
            out[-1] = str(int(out[-1]) + ONES[word])
        elif word in DECADES:
            out.append(f"{DECADES[word]}s")
        else:
            out.append(str({**ONES, **TEENS, **TENS, **SHORT}.get(word, word)))
    return " ".join(out)


def _within(text: str, pairs: int) -> set[str]:
    """The limits that every count in a question is within. Only these may leave the other patients out.

    "How many patients over 80 died?" needs nobody else. "What share of the deaths were over 80?" and "How many
    patients are over 80, and how many died?" do. When in doubt the answer is no: the table then has more detail.
    `pairs` is above 0 if the question already compares patients with a diagnosis and patients without it.
    """
    def limits(part):
        return set(re.findall(r"\b(?:AGE|ILL|STAY)\b", part))

    def subject(count):  # "patients over 80", in "how many patients over 80 died or had sepsis"
        if re.match(rf"(?:and )?{HEAD} {VERB}", count):
            return ""  # "how many had sepsis" names nobody before the verb
        count = re.sub(rf"^(?:(?:and|how likely|how often|{HEAD}|{VERB}) )+", "", count)
        before = re.split(rf"\b(?:{VERB}|to |more |less |likely|often)", count)[0]
        return "" if before == count or re.search(r"\bor\b", before) else before

    groups = re.search(rf"{BY}|\bSEXES\b|\bAGES\b", text)
    text = " ".join(re.sub(BY, " ", text).split())
    # "Could you tell me" names no patients, but "compare the number of women over 80" also needs the others.
    text = re.sub(rf"^(?:(?!{HEAD}|{COMPARING})[a-z]+ )+(?=(?:compare )?{HEAD})", "", text)
    text = re.sub(r"\b(WOMEN|MEN) PEOPLE\b", r"\1", text)  # female patients
    # "men and women" is one group, and so is "died or survived".
    for one, other in (("WOMEN", "MEN"), ("MEN", "WOMEN")):
        text, times = re.subn(rf"\b{one} {JOIN} {other}\b|"  # "septic women and how many men" are two groups
                              rf"(?<!ILL )\b{one} {JOIN} {HEAD} {other}(?= {VERB}|$)", one, text)
        pairs += times
    text, times = re.subn(rf"(?<!and )\b(DIED|DEATHS) {JOIN} (?:{HEAD} (?:who )?(?:DIED|DEATHS)$|"
                          r"(?:who )?(?:DIED|DEATHS)\b)", r"\1", text)
    pairs += times
    # "are over 80 and women" joins two limits on one group, while "over 80 and women" may be two groups.
    text = re.sub(r"\b(?:are|were|is|was)(?: (?:and )?(?:with )?(?:WOMEN|MEN|AGE|ILL|STAY))+",
                  lambda match: match[0].replace(" and", ""), text)
    text = re.sub(rf"\b({WHO}) and (?!{VERB}|who|with)", r"\1 ; ", re.sub(NEXT, "; ", text))
    text = re.sub(LISTED, r"\1; ", text)
    # "Of the patients over 80, how many died?"
    scope = re.match(rf"(?:of|in|for|among) (?:(?!or\b)[^;])*(?=; {HEAD})", text)
    scope = scope[0] if scope else ""
    counts, found = [], []
    for count in text[len(scope):].split(";"):
        if re.search(rf"\b(?:{WHO}|DIED|AGE|ILL|STAY|x)\b", count):
            counts.append(" ".join([*count.split(), ""]))
        elif re.search(PART, count):  # "How many women had a stroke, and what percentage?"
            unclear = not counts or re.search(r"\b(?:of|total|overall)\b", count)
            found.append(limits("" if unclear else subject(counts[-1])))
    if re.search(r"\bout of\b", text) or not (groups or pairs or len(counts) > 1) and re.search(
            rf"{COMPARING}|\b(?:more|less|fewer)\b", text):
        return set()  # a share of others, or a comparison with patients it doesn't mention
    for count in counts:
        if among := re.search(AMONG, count):
            count = among[1]
        elif re.match("how (?:likely|often) ", count) or len(counts) > 1 and re.search(r"\b(?:likely|often)\b", text):
            count = subject(count)
        elif re.search(PART, count):  # everyone it is a share of, and then who counts
            some = re.search(rf"\bof {SOME}(?={VERB}|x\b)", count) or re.search(rf"\bof {SOME}(?=who )", count)
            after = count[some.end():] if some else ""
            # In "the share of patients over 80 among the deaths", it is a share of the deaths.
            count = some[1] if re.search(rf"\b(?:{WHO}|DIED|AGE|ILL|STAY|x)\b", after) and not (
                re.search(r"\b(?:among|in|of|for|between|across)\b", after)) else ""
        elif re.search(r"\bor\b", count):
            count = subject(count)
        found.append(limits(count))
    return limits(scope) | (set.intersection(*found) if found else set())


def read(question: str) -> Reading | None:
    """What the question asks for, or None if any part of it was not understood."""
    return parse(question).reading


def parse(question: str) -> Parsed:
    """Find every limit and group the rules know, and every word they don't."""
    text = whole = normalise(question)
    limits, widths, hours, ill = [], [], [], set()

    def take(pattern, mark="", use=lambda *groups: None):
        """Put a mark in place of every match, so that only words nobody understood are left at the end."""
        nonlocal text

        def found(match):
            use(*[int(g) if g.isdigit() else g for g in match.groups() if g])
            return f" {mark(match[0]) if callable(mark) else mark} "

        text, times = re.subn(pattern, found, text)
        text = " ".join(text.split())
        return times

    # Diagnoses, and the words around them.
    take(r"\b(?:diabetic|hypertensive)s\b", lambda word: word[:-1] + " patients")
    for key, names in NAMES.items():
        take(rf"\b(?:{names})\b", "ILL", lambda key=key: ill.add(key))
    take(r"\b(?:a )?(?:recorded )?diagnosis of (?:a |an )?ILL\b|\bILL diagnosis\b", "ILL")
    take(r"\b(?:diagnosed with|suffer(?:s|ed|ing)?(?: from)?|having) (?:a |an )?ILL\b", "with ILL")
    take(r"\bcases? of ILL\b|\bILL cases?\b", "ILL patients")
    both = apart = 0  # patients with it next to patients without it
    if ill:
        without = r"(?:without|no|non|not|never)(?: (?:have|had|a|an|any|with))* ILL\b"
        both = (take(rf"\bwith (?:(?:and|or|vs|versus) )?{without}|\bILL status\b", "with ILL")
                + take(r"\bby whether (?:or not )?(?:they |(?:the )?patients? )?(?:had |have |has )?(?:a |an )?ILL\b"
                       r"(?: or not\b)?", "by ILL"))
        apart = (take(rf"\b{without}", lambda words: "with ILL" if words.startswith("without") else "ILL")
                 + take(r"\b(?:or )?(?:without|not)(?: it)?(?=$| by\b| per\b)", "ILL"))
    unclear = (not re.search(COUNTING, whole) or re.search(UNFINISHED, whole)
               # counts something else, such as stays
               or not (ill or re.search(rf"{PATIENTS}|{SEX}|{DEATH}|\bcohort\b", whole))
               or re.search(ICU_DEATH, whole))  # the data knows deaths in hospital, not deaths in the ICU itself
    # Time in the ICU. Time in hospital is something else, so it is never read.
    if re.search(rf"\b(?:in|{ICU}) (?:the |an )?(?:{ICU}|stays?)\b", whole):
        def stay(number, unit):
            hours.append(number * HOURS[unit])

        take(rf"\b(?:for )?(?:at least|more than|over|longer than) {N} (hour|day|week)s?\b", "STAY", stay)
        take(rf"\b(?:for )?{N} (hour|day|week)s? or (?:more|longer)\b", "STAY", stay)
        if hours:
            take(rf"\b(?:stay(?:s|ed)?|spent|spend|lasted|lasting|were|was)(?: of| for)? (?=in (?:the |an )?{ICU}|STAY)"
                 rf"|{ICU} stays?\b(?: of)?|\b(?:first|lasted|lasting)\b")
    take(rf"\bin (?:the |an )?{ICU}(?: cohort)?|{ONE}\b{ICU} (?={PATIENTS}|cohort)")
    # Ages.
    take(rf"{N}(?: or {N})? ?year (?:wide )?(?:age )?(?:bands?|groups?|brackets?|ranges?)", "AGES",
         lambda *w: widths.append(w))
    take(r"\bexact ages?\b", "AGES", lambda: widths.append((1,)))
    take(r"\bdecades?(?: of (?:age|life))?\b", "AGES", lambda: widths.append((10,)))
    take(rf"(?:\bin (?:their|the) )?{N}s\b", "AGE", lambda a: limits.append((a, a + 10)))
    take(rf"{AGED}(?:over|above|older than) {N}{YEARS} (?:and|but) (?:under|below|younger than) {N}{YEARS}{NOT_AGE}",
         "AGE", lambda a, b: limits.extend([(a + 1, b)] if a + 1 < b else [(a + 1, None), (None, b)]))
    take(rf"{AGED}(?:between {N}{YEARS} and|(?:between |from )?{N}{YEARS} (?:to|through)) {N}{YEARS}", "AGE",
         lambda a, b: limits.append((a, b + 1)))
    take(rf"{AGED}(?:{N}{YEARS} (?:or|and) (?:older|over|above|up)\b|{N} ?(?:\+|plus\b)|"
         rf"(?:at least|from|not? younger than|not under) {N}{YEARS}{NOT_AGE})", "AGE",
         lambda a: limits.append((a, None)))
    take(rf"{AGED}(?:{N}{YEARS} (?:or|and) (?:younger|under|below)\b|"
         rf"(?:at most|up to|not? older than|not over) {N}{YEARS}{NOT_AGE})", "AGE",
         lambda a: limits.append((None, a + 1)))
    take(rf"{AGED}(?:under|below|less than|younger than) (?:the age of |age )?{N}{YEARS}{NOT_AGE}", "AGE",
         lambda a: limits.append((None, a)))
    take(rf"{AGED}(?:over|above|more than|older than) (?:the age of |age )?{N}{YEARS}{NOT_AGE}", "AGE",
         lambda a: limits.append((a + 1, None)))
    ages = take(r"\bages?\b(?: (?:groups?|bands?|brackets?|ranges?))?", "AGES")
    splits = {name for name, pattern, mark in (
        ("sex", SEX, lambda word: "SEXES" if re.fullmatch(SEXES, word) else "WOMEN" if word[0] in "wf" else "MEN"),
        ("died", DEATH, lambda word: "PEOPLE DIED" if "survivor" in word else
         "DEATHS" if re.search(r"death|mortality|survival|status|outcome", word) else "DIED"),
    ) if take(pattern, mark)}
    take(PATIENTS, "PEOPLE")

    unknown = tuple(word for word in dict.fromkeys(re.findall(r"[a-z0-9+]+", text)) if word not in FILLER)
    limits = frozenset(limits)  # "men over 65 and women over 65" has one limit, not two
    marks = " ".join("x" if word in unknown else word for word in text.split() if word not in ("a", "an", "the", "all"))
    # "The mortality rate" is about deaths. "The rate of sepsis" is a share of everyone.
    marks = re.sub(r"\b(DEATHS|DIED) rates?\b|\brates? of (?=DEATHS|DIED)", r"\1", marks)
    # "septic and non-septic patients", or "patients with sepsis versus without sepsis"
    marks, times = re.subn(
        rf"(?<!with )(?<!had )(?<!have )\bILL {JOIN} ILL\b(?= {WHO})|\bILL {JOIN} (?:with )?ILL\b(?! {WHO})", "ILL",
        marks)
    both += times if apart else 0
    within = _within(" ".join(marks.split()), both)
    # One lower limit picks out patients, unless the question also needs the others.
    divides = len(limits) > 1 or bool(limits) and "AGE" not in within
    if ill and (both or apart or "ILL" not in within):
        splits.add("diagnosis")
    asked = Parsed(None, unknown, limits, frozenset(splits | {"age_band"} if ages or widths else splits), divides,
                   frozenset(ill), bool(re.search(NARROWER, marks)))
    if (unclear or unknown or asked.narrower or re.search(rf"\bby (?:{GROUP} )+or\b", marks)
            or max(len(hours), len(widths), ages, len(ill)) > 1
            or hours and "STAY" not in within):  # a table of long stays can't show the short ones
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
        widths = tuple(math.gcd(*edges, width) for width in (widths[0] if widths else (10,) if ages else (0,)))
    if edges or widths or ages:
        splits.add("age_band")
    if re.search(COMPARING, marks) and not splits - {"died"}:
        return asked  # compares, but not two groups the data can tell apart
    if re.search(PART, marks) and not splits:
        return asked  # a share needs two numbers
    return replace(asked, reading=Reading(
        tuple(d for d in ORDER if d in splits), tuple(widths), max(lows, default=CohortSpec.min_age),
        hours[0] if hours else CohortSpec.min_icu_hours, min(ill, default=None)))


def _preview(query, widths, read_as=None):
    dims, cohort = query["group_by"], query["cohort"]
    diagnosis = DIAGNOSES[query["diagnosis"]].label if "diagnosis" in query else None
    labels = {"age_band": "age", "sex": "recorded sex (male versus female or unknown)",
              "died": "hospital discharge outcome", "diagnosis": f"whether {diagnosis} was recorded"}
    if not dims:
        why = "A single total answers this question."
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
    if diagnosis:
        why += "" if "diagnosis" in dims else f" Count only patients with a recorded diagnosis of {diagnosis}."
        why += f" {DIAGNOSIS_WARNING}"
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
        if asked.narrower:
            missed += ("The data shows only whether a diagnosis was recorded, not its type, its severity, when it "
                       "began or whether it caused a death. ")
        if len(asked.diagnoses) > 1:
            missed += "A count can use one diagnosis at a time. "
        names = ", ".join(d.label for d in DIAGNOSES.values())
        return {"decision": "clarify", "reason": missed + "The data has each patient's age, sex, death in hospital "
                f"and time in the ICU, and whether one of these was recorded: {names}. "
                "Confirm the cohort, filters and count requested."}
    if reading.diagnosis and "diagnosis_counts" not in policy.allowed_outputs:
        return {"decision": "refuse", "reason": "allowed_outputs"}
    minimum = policy.min_age_band_years
    width = min(minimum, 120)
    if "age_band" in reading.splits:
        # The coarsest accepted width preserves the requested resolution.
        # Without one, propose a decade or the site's wider minimum for confirmation.
        width = max(reading.widths) if reading.widths else max(10, minimum)
        if width < minimum or width > 120:
            return {"decision": "clarify", "reason": "The requested bands conflict with site policy. "
                    f"Confirm an allowed grouping (minimum {minimum} years) or request a total."}
    q = CountQuery(group_by=reading.splits, age_band_years=width, epsilon=epsilon, diagnosis=reading.diagnosis,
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
