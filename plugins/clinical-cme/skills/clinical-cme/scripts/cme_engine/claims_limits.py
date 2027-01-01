# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What the bank holds against a demand: the claims that limit it (issue #937, ADR 0045)."""

import bisect
import collections
import re

from .claims_cues import AFTER, BEFORE, CUE_TURNED, cues_of, plain_text
from .claims_links import links_newest
from .library_format import fold_text, fts_split, fts_words
from .subjects import (
    SEARCH_STOP,
    SubjectIndex,
    folded_words,
    sayable,
    subject_list,
    subject_names,
)

# ---------------------------------------------------------------- the words of a demand
#
# A **demand** is an action a round asks of the learner (CONTEXT.md), written as an author writes a
# rubric element or an answer: `repeat NT-proBNP before discharge`, `the decision: hold warfarin and
# give oral vitamin K`. It is read from the left. The longest run of its words that the subject list
# names is a subject; what is left are plain words, and those beside each other are one phrase.
#
# **A name is read strictly here**, stricter than a search by words does. The index compares words by
# their stems, and folding makes some alike that are not: `does` was read as DES (a stent), `embolic`
# as embolisation, `X-ray` as RAI. So an abbreviation is one only as it is written, in its capitals,
# and two words are the same only when they differ in an ending that keeps the sense (`_same_word`).
# The same test is made of a claim's own words, after the index has said which claims to read.
#
# **Each part has a place.** `for`, `to`, `after`, `before`, `because of` … bring in the circumstances
# (`CT head after the fall`), a verb or a new clause the action again. What is asked for is looked for
# first, the circumstances behind it: they mostly tell which patients and which use are meant.
#
# **The condition is not the action.** A condition the item's topic or sub-topic names, or one that
# falls under it, is never looked for (`own`); what the list files under a disease but is a test or a
# drug (natriuretic peptide under heart failure) is. Other conditions the demand names (`condition`)
# count as patients: they bring a claim nearer.
#
# **A general word needs its qualifier.** LIMIT_GENERAL are the labels that say too little alone
# (`ultrasound`, `imaging`, `antibiotic`): a claim must also hold what the demand says beside them (the
# vena cava, the chest), or limit the general thing as such in the item's own condition.


def _set_of(text, between=None):
    return frozenset(text.split(between))


LimitWord = collections.namedtuple("LimitWord", "raw low short folded stem start end")

LIMIT_GENERAL = _set_of(
    "drug|treatment|test|blood test|imaging|ultrasound|computed tomography|x-ray"
    "|magnetic resonance imaging|nuclear imaging|angiography|surgery|procedure|prevention"
    "|follow-up|screening|biopsy|antibiotic|clinical examination|inpatient care|critical care"
    "|specialist referral|discharge planning|nutrition|analgesia|endoscopy|microbiological test"
    "|device|intravenous therapy|intravenous fluid|catheter|palliative care"
    "|lifestyle modification|rehabilitation|primary care|patient education|primary prevention"
    "|vaccination"
    "|secondary prevention",
    "|",
)
# labels too wide to say what a claim is about: neither looked for nor counted
LIMIT_WIDE = _set_of(
    "infection|emergency|symptom|clinical sign|cancer|physiology|criteria|prognosis"
    "|diagnostic reasoning|patient safety|decision making|communication|older adult|adolescent"
    "|sex and gender difference|multimorbidity|cardiovascular disease|lung disease"
    "|neurological disease|kidney disease|liver disease|gastrointestinal disease"
    "|endocrine disease|haematological disease|skin disease|musculoskeletal disease"
    "|psychiatric disorder|autoimmune disease|women's health|urological disease"
    "|evidence appraisal|quality improvement|geriatric medicine",
    "|",
)
# how a thing is given, not what: beside another part only
LIMIT_MANNER = frozenset(("intravenous therapy",))
# these say nothing beside a thing the demand names: `the test is lung ultrasound`
LIMIT_BARE = _set_of("test|treatment|drug|procedure|device", "|")
# what `no drug`, `no treatment` limits: anything a patient is treated with. These subjects are a test, an
# assessment, a referral or a kind of care, and so is what the list files under one of the first set
_NO_DRUG = ("drug", "treatment", "therapy", "medication", "medicine")
_TESTS = _set_of(
    "test|blood test|imaging|biopsy|clinical examination|microbiological test|screening|cancer staging"
    "|coagulation test|cognitive screening test|cardiovascular risk assessment|kidney function"
    "|electrocardiogram|drug safety|ethics|follow-up|patient education|multidisciplinary team"
    "|specialist referral|blood pressure",
    "|",
)
_NO_TREATMENT = _TESTS | _set_of(
    "4ts score|adamts13|air travel|alcohol biomarker|aldosterone|anca|anion gap|ankle-brachial index"
    "|anti-dsdna|anticholinergic burden|anti-factor xa level|antinuclear antibody|arterial blood gas|arterial catheter"
    "|artificial intelligence|assisted dying|bleeding risk|blood glucose|body weight"
    "|bone densitometry|bone marrow examination|breastfeeding|bronchoscopy|c-peptide"
    "|c-reactive protein|cancer survivorship|capillary refill time|cardiac output"
    "|cardiopulmonary exercise testing|care home|caregiver|cha2ds2-vasc score|child-pugh score"
    "|cognition|colonoscopy|complement level|comprehensive geriatric assessment"
    "|continuous glucose monitoring|coronary ct angiography|cortisol testing|critical care"
    "|curb-65 score|cystoscopy|d-dimer|delirium screening|detention under mental health law"
    "|dexamethasone suppression test|diagnostic test accuracy|direct antiglobulin test"
    "|discharge planning|domestic violence|driving|duke criteria|early warning score"
    "|electroencephalography|electrophysiological study|end-of-life care|endoscopic ultrasound"
    "|endoscopy|erythrocyte sedimentation rate|exhaled nitric oxide|faecal calprotectin|fetus"
    "|fluid responsiveness|fractional excretion of sodium|fractional flow reserve|frax"
    "|galactomannan|genetic testing|glasgow coma scale|glasgow-blatchford score|goals of care"
    "|has-bled score|hba1c|hdl cholesterol|heart score|high-value care|hints examination"
    "|hiv testing|home blood pressure monitoring|homelessness|infection control|injury prevention"
    "|inpatient care|interferon-gamma release assay|intravascular imaging|invasive coronary angiography"
    "|joint aspiration|jugular venous pressure|ketone testing|labour and delivery"
    "|ldl cholesterol|light's criteria|lipoprotein(a)|liver fibrosis assessment|lumbar puncture"
    "|mammography|mascc score|medicines reconciliation|meta-analysis|microbial isolate"
    "|molecular tumour testing|natriuretic peptide|nephrology referral|nerve conduction study"
    "|neuroprognostication|nihss|non-inferiority|number needed to treat|nursing care|nyha class"
    "|occupational health|opioid conversion|oral health|pain assessment|palliative care|pandemic"
    "|parathyroid hormone|performance status|perioperative cardiac risk|perioperative care"
    "|perioperative medication management|perioperative pulmonary risk|pharmacist|poison centre"
    "|post-cardiac arrest care|postoperative care|pre-conception care|pregnancy test"
    "|prescribing in pregnancy|primary care|procalcitonin|prostate-specific antigen|pulse"
    "|pulmonary embolism severity index|radiation exposure|randomised controlled trial"
    "|rapid response team|respiratory rate|rheumatoid factor|right heart catheterisation"
    "|serum protein electrophoresis|sexual activity|sick day rules|sleep study|social care"
    "|sofa score|spirometry|stress testing|stroke unit care|telemedicine|testosterone level"
    "|thyroid function test|tilt testing|transgender care|transition of care|travel medicine"
    "|tryptase|tumour marker|urine culture|urine osmolality|wells score",
    "|",
)
# a plain word is something given when the demand says so: by a verb, by its role, or by a dose
_GIVING_VERBS = _set_of(
    "give start add prescribe offer continue begin switch take transfuse replace increase taper reduce"
    " load use try treat"
)
_GIVING_ROLE_RE = re.compile(r"^\s*(?:the |an? )?(?:[\w-]+ ){0,2}?(?:treatment|drug)\s*:", re.I)
_DOSE_RE = re.compile(r"^\W*\d[\d.,]*\s*(?:mg|mcg|µg|μg|micrograms?|g|units?|iu|mmol)\b", re.I)
# a finding that is itself measured: its tests are names of one thing, asked for and answered alike
_MEASURED_AS = _set_of("proteinuria|albuminuria|abnormal liver test", "|")
# what is made good: `potassium is replaced with X` tells how it is given
_MADE_GOOD = _set_of(
    "electrolyte|vitamin|iron|intravenous fluid|corticosteroid|hormone therapy", "|"
)
# more words for a label, in a demand and in a claim
_MORE_NAMES = {
    "treatment": ("treat", "manage"),
    "specialist referral": ("referred",),
    "inpatient care": ("admit",),
    "intravenous fluid": ("hydration", "parenteral fluid"),
    "imaging": ("neuroimaging",),
}
# a verb that is itself a general demand: `treat the bacteriuria`, `screen for`, `refer to`
_GENERAL_VERBS = {
    "treat": "treatment",
    "screen": "screening",
    "monitor": "follow-up",
    "refer": "specialist referral",
    "admit": "inpatient care",
    "discharge": "discharge planning",
}
_VERBS = _set_of(
    "start stop give order measure refer add repeat request obtain perform check switch begin count"
    " continue hold withhold treat offer prescribe arrange admit screen monitor insert place reduce"
    " increase taper replace avoid do send take consult change load lower wait discharge transfer"
    " transfuse intubate anticoagulate drain ask use consider"
)
_STOP_VERBS = _set_of(
    "stop hold withhold discontinue pause omit interrupt cease withdraw wean taper deprescribe"
    " delay defer postpone"
)
# said of a drug, these ask for a measurement, whatever a claim calls it
_MEASURED = _set_of("level levels concentration concentrations monitoring measurement trough assay")
# what these are done with is no treatment
_TEST_VERBS = _set_of("measure check screen monitor test scan count calculate look")
# after these the thing asked for follows a preposition: `refer for`, `switch to`
_VERBS_TO = _set_of("refer ask arrange change switch wait proceed")
_CIRCUMSTANCE = _set_of(
    "for to after before during in because despite although though as if when while since until"
    " against at on from under unless given following owing due"
)
_JOINS = _set_of("and or plus then")  # two actions of one line
_ORGANS = _set_of(
    "liver hepatic kidney kidneys renal heart cardiac lung lungs pulmonary brain cerebral spine"
    " spinal stomach gastric bowel intestinal colon colonic skin eye eyes ocular thyroid pituitary"
    " adrenal prostate prostatic bladder bone bones joint joints muscle nerve oesophageal esophageal"
    " pancreatic pancreas abdominal abdomen chest thoracic biliary bile vascular aortic valve head"
    " neck neurological blood urinary urine clot"
)
# words of a demand that name nothing to look for
_EMPTY = _set_of(
    "decision decisive reason element safety key case plan recognise recognised name named state"
    " states mention mentions say says suspect diagnose diagnosis confirm exclude look looking first"
    " next now today early within hour hours day days week weeks month months minute minutes year"
    " years daily twice once single high low severe mild moderate acute chronic new old main correct"
    " right appropriate needed further one two three four five six seven eight nine ten twelve every"
    " least most second third half another same late soon still also few many several units"
    " whether settle decide judge determine clarify establish verify evaluate assess guide steer"
    " tell answer question help helps aim aims purpose order morning evening night noon midnight"
    " bedtime bedside"
)
_ROLE_RE = re.compile(
    r"^\s*(?:the |an? )?(?:[\w-]+ ){0,2}?(?:decision|reason|element|step|action|plan|answer|test"
    r"|treatment|disposition|follow-up)\s*:\s+",
    re.I,
)
_LIMIT_WORD_RE = re.compile(r"[^\W_]+")
# a name of a drug, a test or a procedure: under a disease in the list, yet not the disease
_THING_RE = re.compile(
    r"(?:ine|mab|nib|cept|gib|stat|tide|sen|limus|parin|platin|dronate|fenac|profen|caine|epam"
    r"|triptan|phylline|tropium|ol|pril|sartan|statin|azole|cycline|mycin|cillin|vir|xacin|ide"
    r"|ate|one|am|ast|cin|gonist|inhibitor|ligation|clipping|coiling|drain|shunt|protector|hygiene"
    r"|protection|ablation|extraction|evacuation|desensiti[sz]ation|challenge|rewarming|cooling"
    r"|repositioning|dressing|emollient|therapy|monitoring|training|tapering|taper|prophylaxis"
    r"|sampling|ratio|score|culture|intervention|acid|fluid|zinc|copper|iron|lipid|cholesterol"
    r"|triglyceride|blast|test|level|count|scan|mannitol|vaccine|serum|plasma|antibody|titre"
    r"|enzyme|urea|glucose|sodium|potassium|prolactin|renin|antitrypsin|elastase|lipase|bilirubin"
    r"|albumin|protein|ozogamicin)$",
    re.I,
)
# a label that is an action whatever it ends in, then one that is a condition
_ACTION_LABEL_RE = re.compile(
    r"(?:study|criteria|osmolality|anticoagulation(?: .*)?|corticosteroid in .*|prescribing .*"
    r"|delivery|safety|accuracy|capacity|non-inferiority|scan|test|testing|assay|graphy|gram|scopy"
    r"|metry|therapy|treatment|drug|inhibitor|antagonist|agonist|blocker|ectomy|plasty"
    r"|(?<!ana)tomy|catheter|catheterisation|monitoring|level|count|ratio|index|score|scale|marker"
    r"|biopsy|stent|pacing|device|vaccine|vaccination|immunoglobulin|insulin|steroid|hormone"
    r"|culture|screening|care|rehabilitation|transplantation|dialysis|ventilation|oxygen"
    r"|transfusion|support|reversal|prophylaxis|resuscitation|exchange|management|adjustment"
    r"|control|conversion|examination|manoeuvre|surgery|repair|resection|closure|drainage|ablation"
    r"|cardioversion|revascularisation|intervention|embolisation|filter|thrombolysis|thrombectomy"
    r"|supplement|feeding|cessation|referral|assessment|staging|planning|training|exercise"
    r"|injection|infusion|antidote|chelation|antibody|puncture|paracentesis|aspiration|debridement"
    r"|sedation|analgesia|anaesthesia|stewardship|contraception|deprescribing|x-ray|defibrillation"
    r"|pneumatic compression|stoma|prevention(?: .*)?|appendage occlusion|weight loss|fibrinolysis"
    r"|sexual activity)$"
)
_CONDITION_LABEL_RE = re.compile(
    r"(?:disease|disorder|syndrome|failure|infection|itis|osis|aemia|oma|pathy|uria|penia|cytosis"
    r"|cancer|tumour|injury|rrhage|bleeding|embolism|thrombosis|stroke|attack|palsy|ulcer|shock"
    r"|arrest|oedema|effusion|pain|crisis|deficiency|excess|tension|cardia|fibrillation|flutter"
    r"|block|stenosis|regurgitation|prolapse|aneurysm|dissection|rupture|perforation|obstruction"
    r"|ischaemia|infarction|abscess|sepsis|fever|cough|dyspnoea|syncope|delirium|dementia|seizure"
    r"|epilepsy|coma|weakness|neuralgia|headache|vertigo|dizziness|loss|insufficiency|resistance"
    r"|overload|poisoning|overdose|toxicity|withdrawal|dependence|abuse|allergy|anaphylaxis|rash"
    r"|eruption|burn|wound|fracture|trauma|fall|frailty|pregnancy|malignancy|metastasis|mass"
    r"|nodule|lesion|bacteria|virus|coccus|hernia|cirrhosis|ascites|jaundice|diarrhoea"
    r"|constipation|nausea|vomiting|dysphagia|incontinence|retention|stone|gout|psychosis|mania"
    r"|depression|anxiety|insomnia|apnoea|asthma|pneumothorax|empyema|haemoptysis|event"
    r"|complication|(?<!therap)y|ism|ia|angina|congestion|dysfunction|diabetes|diabetes mellitus"
    r"|menopause|covid-19|influenza|mpox|measles|syphilis|gonorrhoea|psoriasis|eczema|purpura"
    r"|pruritus|agitation|fatigue|migraine|status epilepticus|hydrocephalus|ileus|volvulus"
    r"|cholestasis|miscarriage|thyroid storm|defect|compression|cataract|lupus.*|.* lupus"
    r"|disseminated intravascular coagulation|heart failure with .*|hepatitis [a-e]"
    r"|chronic hepatitis b|gout flare|copd exacerbation|barrett's oesophagus|tamponade"
    r"|patent foramen ovale|bicuspid aortic valve|cor pulmonale|myasthenia gravis|older adult"
    r"|host|disturbance|ectasis|malabsorption|malnutrition|recipient|altered mental status"
    r"|paralysis|raised intracranial pressure|postpartum period|deterioration|inflammation"
    r"|incidental finding|risk factor|neoplasm|prolongation|staphylococcus aureus|streptococcus .*"
    r"|escherichia coli|klebsiella|pseudomonas aeruginosa|acinetobacter|haemophilus influenzae"
    r"|neisseria meningitidis|listeria monocytogenes|legionella|salmonella|candida|tetanus"
    r"|pertussis|anthrax|rabies|dengue|mrsa|beta-lactamase|enterobacterales"
    r"|asis|myolysis|phylaxis|nervosa|illness|sickness|thrombus|varices|goitre|fistula|stricture"
    r"|(?:drug|transfusion) reaction|rejection|torsion|detachment|malformation|gangrene|necrosis"
    r"|death|bite|intolerance|occlusion|megacolon|vein|polyp|cyst|gangrenosum|vulgaris|nodosa"
    r"|nodosum|abruption|impairment|decline|deficit|phenomenon|.* of unknown origin)$"
)
# the conditions of the list that neither ending tells
_CONDITIONS_TOO = _set_of(
    "abnormal liver test|amenorrhoea|atlantoaxial subluxation|bartonella|bereavement"
    "|bullous pemphigoid|campylobacter|scabies"
    "|cerebral salt wasting|cerebral vasospasm|charcot foot|chikungunya|cholera|cidp"
    "|clonal haematopoiesis|clubbing|coarctation of the aorta|dermatitis herpetiformis|drowning"
    "|electrical storm|emphysema|epistaxis|erythema multiforme|erythroderma|excessive sweating"
    "|extravasation|fever in the returning traveller|flushing|gastroparesis"
    "|genital herpes|haemorrhagic transformation|haemorrhoid|haemothorax|heart murmur"
    "|helicobacter pylori|hepatitis b reactivation|herpes zoster ophthalmicus"
    "|hidradenitis suppurativa|hyperemesis gravidarum|hyperosmolar hyperglycaemic state|impetigo"
    "|infection risk with biologic therapy|inoca|intoxication with alcohol|livedo reticularis"
    "|macular degeneration|mallory-weiss tear|mild autonomous cortisol secretion|minoca|mumps"
    "|mycobacterium avium complex|mycoplasma genitalium|mycoplasma pneumoniae|myoclonus"
    "|osteonecrosis of the jaw|overactive bladder"
    "|paget disease of bone|palpitation|polycythaemia vera|polymyalgia rheumatica"
    "|post-covid condition|premature ventricular complex|red eye|rubella|scrub typhus|shigella"
    "|siadh|small intestinal bacterial overgrowth|stillbirth"
    "|stevens-johnson syndrome and toxic epidermal necrolysis|subacute combined degeneration"
    "|suicide risk|tetralogy of fallot|tinnitus|tophus|torsades de pointes"
    "|tremor|uterine fibroid|vasomotor symptom|vitiligo",
    "|",
)
# the ending of a word that is another word than the stem without it
_TURNING_RE = re.compile(
    r"(?:(itis)|(ism)s?|(ness)|(it)(?:y|ies)|(iz)(?:e|ed|es|ing|er|ation|ations))$"
)
# a name's word, and the words of its stem that are not it
_FALSE_FRIENDS = {
    "medication": ("medical", "medically"),
    "lactation": ("lactate", "lactated"),
    "isolation": ("isolated", "isolate", "isolates"),
    "refer": ("reference", "references"),
    "aggression": ("aggressive", "aggressively"),
    "emergency": ("emerging", "emerge", "emerged", "emerges", "emergence"),
    "emergent": ("emerging", "emerge", "emerged", "emerges", "emergence"),
    "stimulant": ("stimulation", "stimulating", "stimulated", "stimulate", "stimulates"),
    "stimulants": ("stimulation", "stimulating", "stimulated", "stimulate", "stimulates"),
    "staging": ("stage", "stages", "staged"),
    "embolization": ("embolic", "emboli", "embolus"),
    "operation": ("operative", "operating"),
    "ambulation": ("ambulance", "ambulances"),
    "ambulate": ("ambulance", "ambulances"),
}
# an adjective alone is no name: `empirical antifungals` are not empirical antibiotics
_LOOSE = _set_of("empirical empiric prophylactic systemic routine")
# these make a label of a class and leave it that class: antibiotic prophylaxis is an antibiotic
_KINDLESS = _LOOSE | _set_of("prophylaxis therapy treatment")
# what stands over a drug or a test in the list without being its class: said of them it says nothing here
_NO_CLASS = _set_of(
    "drug|treatment|electrolyte|sedation|antidote|psychotropic drug|anti-inflammatory drug"
    "|cancer treatment|anticancer drug|perioperative care|postoperative care|infection control"
    "|blood pressure|airway management|drug safety|nutrition|prevention|analgesia|critical care"
    "|inpatient care",
    "|",
)
LIMIT_NAME_WORDS = 8  # of a label or synonym
_WORDS_READ = {}


def limit_words(text):
    """The words of a text: each as written, in lower case, whether it is an abbreviation (`short`),
    folded, stemmed, and its place."""
    out = []
    for m in _LIMIT_WORD_RE.finditer(text):
        raw = m.group(0)
        read = _WORDS_READ.get(raw)
        if read is None:  # `cultures` and `culture` are folded apart: here one stem
            read = _WORDS_READ[raw] = [
                (raw.lower(), _abbreviation(raw), w, fts_words(re.sub(r"res$", "ers", w))[0])
                for w in fts_split(fold_text(raw))
            ]
        for low, short, folded, stem in read:
            out.append(LimitWord(raw, low, short, folded, stem, m.start(), m.end()))
    return out


def _abbreviation(raw):
    return sum(c.isupper() for c in raw) > 1


def _turning(folded):
    m = _TURNING_RE.search(folded)
    return next(x for x in m.groups() if x) if m else ""


def _same_word(name, word):
    """Whether `word` of a text is `name`, a word of a label or of a demand."""
    if name.short:
        return name.raw.rstrip("s") == word.raw.rstrip("s")
    return name.folded == word.folded or (
        name.stem == word.stem
        and _turning(name.folded) == _turning(word.folded)
        and word.folded not in _FALSE_FRIENDS.get(name.folded, ())
    )


def _same_run(name, words):
    return len(name) == len(words) and all(map(_same_word, name, words))


def _places(name, words):
    """Where in `words` the run `name` starts."""
    n = len(name)
    return [i for i in range(len(words) - n + 1) if _same_run(name, words[i : i + n])]


def _asked_as(words):
    """The phrases the index is asked for a run of words: a plural in -res is folded apart."""
    out = [()]
    for w in words:
        forms = [w.folded]
        if w.low.endswith("re"):
            forms += folded_words(w.low + "s")
        elif w.low.endswith("res"):
            forms += folded_words(w.low[:-1])
        out = [p + (f,) for p in out for f in forms][:8]
    return [p for p in out if sayable(p)]


def _said_as(part):
    """The same for a part without a label, under each of its names."""
    return [p for name in [part.words] + part.alike for p in _asked_as(name)]


def _is_thing(word):
    """Whether a word that the list files under a disease names a drug, a test or a procedure."""
    word = word[:-1] if word.endswith("s") else word
    return bool(_THING_RE.search(word) or _ACTION_LABEL_RE.search(word))


def limit_condition(label):
    """Whether a label of the subject list names what a patient has, not something to be done."""
    if label in _CONDITIONS_TOO:
        return True
    return bool(_CONDITION_LABEL_RE.search(label)) and not _ACTION_LABEL_RE.search(label)


def _names_condition(label, words):
    """Whether `words` name the condition `label`, and not a drug or a test filed under it."""
    if not limit_condition(label):
        return False
    if any(w.short for w in words):
        return True
    said, last = " ".join(w.low for w in words), words[-1].low
    if _ACTION_LABEL_RE.search(said) and folded_words(said) != folded_words(label):
        return False  # enteroscopy, under obscure bleeding
    if last.endswith("s") and not last.endswith(("ss", "is", "us")):
        last = last[:-1]
    return bool(
        _CONDITION_LABEL_RE.search(last)
        or _CONDITION_LABEL_RE.search(said)
        or folded_words(said) == folded_words(label)
        or (len(words) == 1 and re.search(r"(?:ic|al|ous|oid|ive|sis|ed)$", last))
    )


class LimitNames:
    """The names of the subject list, read strictly, and what is over and under each label."""

    def __init__(self, index):
        self.index, self.words, self.named = index, {}, {}
        self.short = {}  # {an abbreviation as the index holds it: how it is written}
        self.longest = {}  # {the stem of a name's first word: the words of the longest such name}
        for label in index.subjects:
            names = subject_names(label, index.subjects) + list(_MORE_NAMES.get(label, ()))
            self.words[label] = [w for w in map(limit_words, names) if sayable(_folds(w))]
            for words in self.words[label]:
                if len(words) == 1 and words[0].short:
                    self.short.setdefault(_folds(words), set()).add(words[0].raw)
                held = self.named.setdefault(tuple(w.stem for w in words), [])
                if label not in held:
                    held.append(label)
                first = words[0].stem
                self.longest[first] = max(len(words), self.longest.get(first, 0))

    def at(self, words, i):
        """(how many words from `i` name a subject, its labels), the longest name first; (0, [])."""
        first = words[i]
        longest = min(self.longest.get(first.stem, 0), LIMIT_NAME_WORDS, len(words) - i)
        for n in range(longest, 0, -1):
            run = words[i : i + n]
            alone = n == 1 and not first.short
            if alone and (first.low in SEARCH_STOP or first.low in _LOOSE or len(first.low) < 2):
                continue
            labels = [
                x
                for x in self.named.get(tuple(w.stem for w in run), ())
                if any(_same_run(name, run) for name in self.words[x])
            ]
            if labels:
                return n, labels
        return 0, []

    def spots(self, words):
        """The subjects a text names, in order: [(first word, last word, labels)]."""
        out, i = [], 0
        while i < len(words):
            n, labels = self.at(words, i)
            if n:
                out.append((i, i + n - 1, labels))
            i += n or 1
        return out

    def over(self, labels):
        """{label: how far above} of what `labels` fall under."""
        out, todo = {}, [(x, 1) for x in labels]
        for label, far in todo:  # grows as it is read
            for parent in self.index.subjects[label].get("broader") or []:
                if parent not in out and parent not in labels:
                    out[parent] = far
                    todo.append((parent, far + 1))
        return out

    def under(self, labels):
        """What falls under `labels` as a kind of them: under an action no condition, nor what only
        falls under one (hypokalaemia stands under potassium, and is not potassium)."""
        if all(limit_condition(x) for x in labels):
            return self.index.below(labels)
        out, todo = [], list(labels)
        for label in todo:  # grows as it is read
            for x in self.index.under.get(label, ()):
                if not limit_condition(x) and x not in todo:
                    out.append(x)
                    todo.append(x)
        return out

    def measured(self, labels):
        """The names of the tests that measure one of `labels`: UPCR, the urine protein."""
        return [
            words
            for x in labels
            if x in _MEASURED_AS
            for words in self.words[x]
            if not _names_condition(x, words) or words[-1].short
        ]

    def phrases(self, labels):
        """What the index is asked for `labels`."""
        found = [p for x in labels for words in self.words[x] for p in _asked_as(words)]
        return list(dict.fromkeys(found))


def _folds(words):
    return tuple(w.folded for w in words)


class DemandPart:
    """One thing a demand names: a subject, by its `labels`; or a phrase (no labels), which the list
    lacks or files under a disease (`under`)."""

    def __init__(self, words, labels, action, verb):
        self.words, self.labels, self.action = words, labels, action
        self.enough = len(words)  # how many of its words name it, where it has no label
        self.name = " / ".join(labels) or " ".join(w.raw for w in words)
        self.verb = verb
        self.stops, self.tests = verb in _STOP_VERBS, verb in _TEST_VERBS
        self.under, self.condition, self.last = [], False, -1
        self.general = bool(labels) and all(x in LIMIT_GENERAL for x in labels)
        self.own = False  # it is the item's condition
        self.aside = False  # it stands in brackets
        self.gives = verb in _GIVING_VERBS or verb in _STOP_VERBS
        self.group = 0  # which of the things joined by `and`, `or`, a comma
        self.alike = []  # other names of the same measurement
        self.held = set()  # the claims that hold it

    def phrase(self):
        self.labels, self.general = [], False
        self.name = " ".join(w.raw for w in self.words)


def _verb(raw):
    """A word as a verb of doing: `starts`, `starting`."""
    for end in ("", "s", "es", "ing", "ting", "ping"):
        if raw.endswith(end):
            for stem in (raw[: len(raw) - len(end)], raw[: len(raw) - len(end)] + "e"):
                if stem in _VERBS or stem in _STOP_VERBS:
                    return stem
    return None


def demand_parts(text, names):
    """The parts of a demand, in its order: [DemandPart]. `names`: LimitNames."""
    treatment = bool(_GIVING_ROLE_RE.match(text))
    text = _ROLE_RE.sub("", text)
    words = limit_words(text)
    parts, seen, i, action, verb, end = [], set(), 0, True, None, 0
    outside = None  # what held before a bracket opened
    group = 0

    def put(part, key):
        part.group = group
        part.gives |= treatment or bool(_DOSE_RE.match(text[part.words[-1].end :]))
        if key not in seen:
            seen.add(key)
            parts.append(part)

    while i < len(words):
        w, raw = words[i], words[i].low
        gap, said = text[end : w.start], _verb(raw)
        group += raw in _JOINS or bool(
            re.search(r"[,;+/]", text[words[i - 1].end if i else 0 : w.start])
        )
        if re.search(r"[;:]|\.\s", gap):
            action, verb = True, None
        if "(" in gap:
            action, said, outside = False, None, (action, verb)
        elif ")" in gap and outside:
            (action, verb), outside = outside, None
        if action and said in _GENERAL_VERBS and _GENERAL_VERBS[said] in names.words:
            n, labels = 1, [_GENERAL_VERBS[said]]
        elif said:
            n, labels = names.at(words, i)
            n, labels = (n, labels) if n > 1 else (0, [])
        else:
            n, labels = names.at(words, i)
        if said:
            action, verb = True, said
        if labels:
            run = words[i : i + n]
            i, end = i + n, run[-1].end
            part = DemandPart(run, labels, action and raw not in _CIRCUMSTANCE, verb)
            part.aside = outside is not None
            if all(x in LIMIT_WIDE for x in labels) or (n == 1 and raw in _ORGANS):
                part.phrase()
                part.action = False
            else:
                part.condition = all(_names_condition(x, run) for x in labels)
                if not part.condition and all(limit_condition(x) for x in labels):
                    part.under = labels
                    part.alike = names.measured(labels)
                    part.phrase()
            put(part, tuple(labels))
            continue
        i, end = i + 1, w.end
        if raw in _CIRCUMSTANCE:
            before = _verb(words[i - 2].low) if i > 1 else None
            first = _verb(words[0].low)
            action = before in _VERBS_TO or (first in _VERBS_TO and raw in ("to", "for"))
            continue
        if said or raw in SEARCH_STOP or raw in _EMPTY or len(raw) < 3 or raw.isdigit():
            continue
        last = parts[-1] if parts else None
        if (
            last is not None
            and last.last == i - 2
            and last.action == action
            and "," not in gap
            and raw not in _ORGANS
            and last.words[0].low not in _ORGANS
        ):  # beside a plain word: one phrase
            last.words, last.last = last.words + [w], i - 1
            last.phrase()
            last.gives |= bool(_DOSE_RE.match(text[w.end :]))
            continue
        part = DemandPart([w], [], action, verb)
        part.last, part.aside = i - 1, outside is not None
        put(part, w.stem)
    return parts


# ---- whether a line asks for something, and whether for two things (#939)
#
# For the author of a rubric, who is told that a line called reasoning names something to order or to give
# (`demand_asks`), and that one line asks for two things (`demand_joins`). Both are rules on words and can err, so
# the first is only a warning, and the second stops no round. A line joins two actions where a second verb of
# doing follows an `and` with an object of its own (`hold warfarin and give vitamin K`; not `taper it`), or where
# two things are named in one list (`ferritin and transferrin saturation`); not what one thing holds (`aspirin
# and clopidogrel` after `with`, the chest and the abdomen of a CT), and not either of two (`or`).

_JOINED_RE = re.compile(
    r"\s*(,(?!\s*(?:and|then|plus)\b)|[;+&]|,?\s*\b(?:and|plus|then)\b(?:\s+then\b)?)\s*", re.I
)
_HOLDS = (
    r"with|without|between|including|containing|cover|covers|covering|such\s+as|that|which|who|about|against"
    r"|using|by|both|as|to|because|if|when|once|until|after|before|during|within|unless|from"
)
_HOLDS_RE = re.compile(r":|\b(?:%s)\b" % _HOLDS, re.I)
_HOLDS_LOOSELY_RE = re.compile(
    r"\b(?:of|for|in|at|on)\b", re.I
)  # `a CT of the abdomen and a lipase`
# what opens a part of a line that goes with the one before it
_GOES_WITH_RE = re.compile(
    r"(?:%s|of|for|in|at|on|or|nor|not|but|rather|\d\S*|others?|any\s+other|all\s+other|its|their"
    r"|the\s+(?:rest|others?))\b" % _HOLDS,
    re.I,
)
_ALSO_RE = re.compile(r"(?:then|also|at\s+once|now|first|next|immediately|early|promptly)\s+", re.I)
_DOES_RE = re.compile(r"([a-z-]+)\s+(it|them|this|that|these|those|so|again)?\b", re.I)
_DONE_RE = re.compile(
    r"\b(?:requested|ordered|given|started|stopped|withheld|repeated|measured|sent|taken|performed"
    r"|arranged|booked|prescribed|administered|referred|admitted|discharged)\b",
    re.I,
)
# verbs of doing that say nothing of a test or a drug, for this alone
_DOES_TOO = _set_of(
    "call tell explain inform contact keep lay recheck isolate notify discuss advise teach educate warn"
    " document observe watch raise restrict correct resume restart titrate adjust warm cool feed reassess"
    " review examine search book drain target reverse lower fit apply"
)


def demand_names():
    """LimitNames of the list that ships, for reading one line after another."""
    return LimitNames(SubjectIndex(subject_list()))


def _does(text):
    """(whether a text opens with a verb of doing, whether its object is what was named before it)."""
    m = _DOES_RE.match(_ALSO_RE.sub("", text, count=1))
    word = m.group(1).lower() if m else ""
    known = _verb(word) or word in _DOES_TOO or word in _TEST_VERBS
    return bool(known), bool(m and m.group(2))


def _things(text, names):
    """The parts of a text that name something to order, to give or to do; not what a patient has."""
    parts = [p for p in demand_parts(text, names) if (p.labels or p.under) and not p.condition]
    return [p for p in parts if not p.labels or not set(p.labels) <= LIMIT_WIDE]


def demand_asks(text, names, named=True):
    """Whether a line opens with a verb of doing or, with `named`, names a test, a drug or a procedure, or
    says that something is ordered or given (`torvin in the first bloods` is found by neither: a made-up name)."""
    text = _ROLE_RE.sub("", text)
    return _does(text)[0] or named and (bool(_DONE_RE.search(text)) or bool(_things(text, names)))


def demand_joins(text, names):
    """Whether a line asks for two things."""
    text = _BRACKETS_RE.sub(" ", _ROLE_RE.sub("", text))
    first, *rest = _JOINED_RE.split(text)
    named, held = bool(_things(first, names)), bool(_HOLDS_RE.search(first))
    loosely = bool(_HOLDS_LOOSELY_RE.search(first))
    for how, part in zip(rest[::2], rest[1::2]):
        part = part.strip()
        does, same = _does(part)
        if does and not same:
            return True
        if same or not part or _GOES_WITH_RE.match(part):
            held = held or not same
            continue
        again = bool(_things(part, names))
        apart = not loosely or re.match(r"an?\s", part, re.I)
        if named and again and how != "," and not held and apart:
            return True
        named, held = named or again, held or bool(_HOLDS_RE.search(part))
        loosely = loosely or bool(_HOLDS_LOOSELY_RE.search(part))
    return False


# ---------------------------------------------------------------- the claims that limit a demand
#
# For each thing a demand asks for, the claims are found that hold it, by its own names, those of what
# falls under it, or those of what it falls under (what is said against antibiotics limits one), and
# whose statement limits something (`bank.limits`, claims_cues.py). They are read, the most promising
# first, and one counts only when a cue is said **of that thing** (`_bearing`): of the thing before
# `is not needed`, not of the thing after; not across a clause; and not when the thing only comes with
# another (`X without Y did not help`, `X is not recommended before Y`, `patients on Y`).
#
# A demand to stop something is limited by what is said against stopping it; what is said against the
# thing itself speaks for the demand, and is not given.
#
# In order, by a sum of whole numbers: how strongly the cue bears (LIMIT_WORTH), how near the claim is
# to the case (LIMIT_NEAR), whether it names the very thing (LIMIT_NAMED), and what else of the demand
# it holds, by its rarity. Each further claim on the same thing counts for LIMIT_STEP less, so that two
# actions in one line are both covered. At a tie the claim's number, which is its rank by standing,
# tier, newest source and id (claims_index.py). The weights were tried on demands written from claims
# read at random: the result hardly moves with them, so they are round. A claim from another branch
# that names other patients only is left out, unless it shares more of the demand.

LIMITS_TOP = 5
LIMIT_LOOK = 400  # claims read for each thing asked for
LIMIT_LOOK_NONE = 50  # and of those that say it of any drug
LIMIT_FEW = 10  # claims with a plain word that make it rare in any bank, however small
LIMIT_CHECKED = (
    200  # an abbreviation that more than one claim in so many holds is looked up as written
)
LIMIT_WORTH = {3: (36, 27), 2: (30, 18), 1: (15, 0)}  # by a cue's strength: said of it, loosely so
LIMIT_NEAR = {  # where a claim stands to the case: as it is said, what it is worth
    "both": ("this condition, own topic", 21),
    "own": ("own sub-topic", 18),
    "topic": ("own topic", 15),
    "condition": ("this condition", 12),
    "field": ("same field", 3),
    "far": ("elsewhere", 0),
}
LIMIT_NAMED = {"own": 9, "under": 6, "over": 3, "general": 1, "none": 0}
LIMIT_BESIDE = 24  # at most, for what else of the demand a claim holds
LIMIT_STEP = 6
LIMIT_OWN_WORD = 6
LIMIT_ALONE = 9  # what a general word loses where the claim holds nothing else of the demand
LIMIT_SAYS = 60  # characters of the words that limit
_CASE_NEAR = LIMIT_NEAR["condition"][1]  # filed under the item's topic, or on its condition
_CASE_OWN = LIMIT_NEAR["both"][1]

_CLAUSE_RE = re.compile(
    r"[;:]|\.(?=\s|$)|, (?:and|or|so) |,? \b(?:but|whereas|although|though|while|however|except|yet"
    r"|unlike|because)\b"
)
_SENTENCE_RE = re.compile(r"\.(?=\s|$)|;")
_MARK_RE = re.compile(r"[,;:()]|\.(?=\s|$)")
_BRACKETS_RE = re.compile(r"\([^()]*\)")
# what stands before a thing and leaves it the thing spoken of
_PLAIN_BEFORE = _set_of(
    "the a an any this that these such both all other more early late routine regular oral"
    " intravenous iv high low dose systemic topical empirical empiric prophylactic repeat repeated"
    " serial additional adjunctive further long short term standard conventional inhaled direct full"
    " prolonged continuous daily single initial line immediate high-dose low-dose rapid new adjuvant"
    " concomitant simultaneous"
)
_BRINGS_IN = _set_of(
    "in during before after while when if unless with without by from than versus vs among despite"
    " under until because since on at as within between compared over to for having undergoing"
    " receiving taking given needing awaiting treated managed beyond except besides"
)
# these open a clause of their own, whose subject may be the thing
_OPENS_CLAUSE = _set_of("because since while when if unless until although though")
_IS = _set_of("is are was were be been being")
_WITH = _set_of("with by on from")
# after these `with X`, `by X` is the thing itself: `treatment with X`, `guided by X`
_CARRIES = _set_of(
    "combining combine combined treatment therapy treating prophylaxis prevention monitoring"
    " management use dose"
    " dosing course regimen combination guided directed driven based steered start starting started"
    " imaging testing screening assessment sedation reversal support replacement results experience"
    " trials trial studies success"
)
# between a cue and the thing, and nothing in themselves: `insufficient for a recommendation on X`
_CARRIED = _set_of(
    "recommendation recommendations use role benefit effect effects efficacy safety value using"
    " giving adding recommending supporting starting"
)
_FOR_THIS = _set_of(
    "evidence support role roles indication indications need needs benefit benefits case data"
    " rationale place justification reason reasons grounds argument recommendation recommendations"
    " value use"
)
_DOING = _set_of(
    "use give offer start begin add order measure perform repeat do take prescribe administer request"
    " obtain send screen test treat monitor check continue insert place switch refer admit transfuse"
    " choose keep support recommend justify advise suggest favour guide show"
)
# the prepositions that lead from a cue to what it limits
_OF_PROOF = _set_of(
    "for of that from on about with behind to whether in regarding by supporting favouring"
)
_LEADS = {
    "no evidence": _OF_PROOF,
    "no benefit from": _OF_PROOF,
    "limited evidence": _OF_PROOF,
    "evidence is thin": _OF_PROOF,
    "unclear": _OF_PROOF,
    "not waited for": _set_of("for by to until while on in pending"),
    "contraindication to": _set_of("to for against"),
    "kept going": _set_of("of from"),
    "not at once": _set_of("of from"),
    "not recommended": frozenset(("to", "that")),
    "not needed": frozenset(("to", "that")),
    "not shown": frozenset(("to", "that")),
}
_SAYS = _set_of(
    "suggest suggests suggested support supports supported show shows showed indicate indicates"
    " favour favours favoured"
)
_WHOLE_SENTENCE = ("class iii", "weak grade")
_STANDS_FOR = _set_of("it its they their both these this neither either all such none")
_OUTCOMES = ("does not help", "no better", "no benefit", "failed to", "raises the risk", "worsens")
_GIVEN = _set_of("given receiving received taking treated assigned randomised randomized allocated")
_KINDS_OF = _set_of(
    "specific effective particular available approved licensed proven known curative"
)
_SAYS_STUDIED = ("not shown", "no such")
_HALTING_RE = re.compile(
    r"(?:stop|discontinu|withh|withdraw|interrupt|cessation|omit|omission|paus|taper|holding)"
)
# the cues by which `no drug`, `any other treatment` limits what is asked for
_NONE_CUES = ("no", "no such", "no evidence", "nothing", "neither", "not", "no longer")


def limit_case(sid, *blueprints):
    """(topic, its title, the sub-topic's label) of a sub-topic or topic id, from the first of
    `blueprints` that has it, or None."""
    for blueprint in blueprints:
        for domain in blueprint.values():
            if not isinstance(domain, dict):
                continue
            topics, subs = domain.get("topics") or {}, domain.get("subtopics") or {}
            if sid in topics:
                return sid, str(topics[sid]), ""
            for topic, group in subs.items():
                if sid in group:
                    entry = group[sid] if isinstance(group[sid], dict) else {}
                    return topic, str(topics.get(topic) or ""), str(entry.get("label") or "")
    return None


def demand_subjects(text, index):
    """What a demand asks for, as labels of the subject list, for a link (#942): the test, the drug or the step,
    never the patients nor a word that says nothing beside it (`test`, `treatment`). Without an action in it, all
    it names but conditions. [] when the list has no name for it. And whether the demand is to stop it: of
    several actions, those of the first one's direction. `index`: SubjectIndex."""
    parts = [p for p in demand_parts(text, LimitNames(index)) if p.labels and not p.condition]
    parts = [p for p in parts if not set(p.labels) & LIMIT_MANNER] or parts
    parts = [p for p in parts if p.action] or parts
    parts = [p for p in parts if not set(p.labels) <= LIMIT_BARE] or parts
    stops = bool(parts and parts[0].stops)
    return list(dict.fromkeys(x for p in parts if p.stops == stops for x in p.labels)), stops


def _case_names(sid, names, blueprints):
    """What the topic and the sub-topic `sid` name: (the topic, the labels of its conditions with those
    under them, the labels its title names, the stems of the plain words, the title's plain phrases)."""
    topic, *texts = limit_case(sid, *blueprints) or (None, "", "")
    own, title, words, plain = [], set(), set(), []
    for k, text in enumerate(texts):
        for p in demand_parts(text, names):
            labels = p.labels or (p.under if k == 0 else [])
            own += [x for x in labels if limit_condition(x)]
            if not labels:
                words |= {w.stem for w in p.words}
            if k == 0:
                title |= set(labels)
                plain += [] if labels else _asked_as(p.words)
    own = list(dict.fromkeys(own))
    return (
        topic,
        own + [x for x in names.index.below(own) if limit_condition(x)],
        title,
        words,
        plain,
    )


def _is_own(part, own, words):
    """Whether a part of a demand is what its case is about: the condition is never the action."""
    return bool(
        (part.condition and own & set(part.labels))
        or (own & set(part.under) and not _is_thing(part.words[-1].low))
        or (not part.labels and not part.under and {w.stem for w in part.words} <= words)
    )


def _within(place, spans):
    return any(a <= place < b for a, b in spans)


class _Read:
    """A claim read for what its cues are said of."""

    def __init__(self, claim, names):
        self.claim = claim
        self.text = plain_text(claim["statement"])
        self.words = limit_words(claim["statement"])
        self.low = [w.low for w in self.words]
        self.starts = [w.start for w in self.words]
        self.spots = names.spots(self.words)
        self.cues = cues_of(self.text)
        # the first words of the things named that can be done: conditions and wide labels aside
        self.acts = [
            first
            for first, _, labels in self.spots
            if any(not (x in LIMIT_WIDE or x in _NO_CLASS or limit_condition(x)) for x in labels)
        ]
        inside = [m.span() for m in _BRACKETS_RE.finditer(self.text)]
        self.clauses, self.sentences = (
            [m.start() for m in breaks.finditer(self.text) if not _within(m.start(), inside)]
            for breaks in (_CLAUSE_RE, _SENTENCE_RE)
        )

    def word_at(self, char):
        """The number of the word that holds or stands before the character `char`."""
        return bisect.bisect_right(self.starts, char) - 1

    def parted(self, breaks, start, end):
        return bisect.bisect_left(breaks, start) != bisect.bisect_left(breaks, end)

    def said_words(self, cue):
        """The words of the sentence a cue stands in, to tell when two claims limit alike."""
        i = bisect.bisect_left(self.sentences, cue.start)
        start = self.sentences[i - 1] if i else 0
        end = self.sentences[i] if i < len(self.sentences) else len(self.text)
        return tuple(
            w.stem
            for w in self.words
            if start <= w.start < end and w.folded not in ("a", "an", "the")
        )


def _comes_with(read, first):
    """Whether the thing at word `first` only comes with what its clause is about: `without X`,
    `after four days of X`, `patients on X`, `to shorten X`."""
    low, k = read.low, first - 1
    if low[first] in _BRINGS_IN:  # `after surgery` is a name of the list
        return True

    def apart(i):
        return _MARK_RE.search(read.text, read.words[i].end, read.words[i + 1].start) is not None

    def brings_in(i):
        word, before = low[i], low[i - 1] if i else ""
        if before in ("it", "them", "this", "these") and i > 1:
            before = low[i - 2]
        if word == "for":
            return before not in _FOR_THIS
        return not (word in _WITH and before in _CARRIES)

    inside = {i for a, b, _ in read.spots if b < first for i in range(a, b + 1)}
    acts = {i for a, b, _ in read.spots if a in read.acts for i in range(a, b + 1)}
    while k >= 0 and first - k < 8 and not apart(k):
        if low[k] in _OPENS_CLAUSE or (low[k] in _BRINGS_IN and k + 1 in acts and k + 1 < first):
            return False  # `on statins CK needs no check`: it brings in the statins
        if low[k] in _BRINGS_IN:
            return brings_in(k)
        if low[k] == "of":  # days of X: what brings the days in
            k -= 1
            for _ in range(2):
                if k < 0 or apart(k) or low[k] in _BRINGS_IN or low[k] == "of":
                    break
                k -= 1
            return k >= 0 and not apart(k) and low[k] in _BRINGS_IN and brings_in(k)
        if low[k] in ("and", "or", "plus"):  # `with A or X`: what brings A in
            k -= 1
            while k >= 0 and k in inside and not apart(k):
                k -= 1
            if k >= 0 and low[k] not in _BRINGS_IN and k + 1 not in inside:
                k -= 1
            continue
        if low[k] in _IS:  # `patients who are on X`, `that is X`
            return True
        if low[k] in _PLAIN_BEFORE or low[k].isdigit() or low[k].endswith("ly"):
            k -= 1
        elif k in inside:  # hip fracture surgery
            k -= 1
        else:
            return k > 0 and low[k - 1] == "to"
    return False


def _led_away(read, cue, first):
    """Whether the words from a cue to the thing at word `first` lead to another thing:
    `not recommended before X`, `no evidence that Y helps in X`."""
    path = read.low[read.word_at(cue.end - 1) + 1 : first]
    leads = _LEADS.get(cue.name, ())
    if path and path[0] in ("it", "them"):  # `avoid it and give X`
        return True
    if cue.name == "not waited for" and not cue.turned:  # `do not delay X`: only what X waits for
        if read.low[read.word_at(cue.end - 1)] not in leads and not leads & set(path):
            return True
        while path and path[0] not in leads:
            path = path[1:]
    if cue.name == "limited evidence" and _SAYS & set(path):  # `limited data suggest X helps`
        return True
    for i in range(len(path) - 1, 0, -1):  # `too thin to make a recommendation on X`
        if path[i] in leads and path[i - 1] in _CARRIED:
            path = path[i + 1 :]
            break
    if cue.reach <= 5 and _MARK_RE.search(read.text, cue.end, read.words[first].start):
        return True
    while path and (path[0] in _PLAIN_BEFORE or path[0] in leads or path[0] in _CARRIED):
        if path[0] == "to" and len(path) > 1 and path[1] not in _DOING:
            break
        path = path[1:]
    return any(w in _BRINGS_IN or w == "of" for w in path)


def _bearing(read, first, last, stops, whole=True, own=False, made_good=False):
    """(worth, cue) of the cue that bears most on the thing at words `first` to `last`; (0, None).
    `stops`: the demand is to stop it. `whole` false: it is `drug` or `treatment`, which limits a thing
    asked for when none is said to be of use, or (`own`: the claim is on the case's condition) when
    treating as such is spoken against. `made_good`: it is replaced when it is given."""
    best, start, end = (0, None), read.words[first].start, read.words[last].end
    beside = read.low[max(0, first - 3) : first] + read.low[last + 1 : last + 2]
    halted = any(_HALTING_RE.match(w) for w in beside)
    with_other = None
    for cue in read.cues:
        if cue.turned != stops and not (halted and not cue.turned):
            continue
        if stops and cue.name == "stopped":  # that it is stopped is no word against stopping it
            continue
        if made_good and cue.name == "replaced":
            continue
        if cue.name == "without" and _fails_after(read, cue):  # `Y without X did not help`
            continue
        none = _said_none(read, cue, first)
        if (
            not whole
            and not none
            and not (own and cue.strength > 2 and _as_such(read, first, last))
        ):
            close = cue.start < start < cue.end or abs(first - read.word_at(cue.end)) <= 4
            if cue.name not in _NONE_CUES or not close:
                continue
        if halted and not stops and cue.name != "stopped":
            continue  # against stopping it: for the thing
        if cue.start < end and start < cue.end:  # within the cue's own words
            loose = 0
            if cue.side == BEFORE and cue.start < start and end != cue.end and not none:
                continue
            if cue.name in _SAYS_STUDIED and end == cue.end:  # `has not been tested` is no test
                continue
        else:
            before = end <= cue.start
            low, high = (end, cue.start) if before else (cue.end, start)
            clause = not read.parted(read.clauses, low, high)
            sentence = clause or not read.parted(read.sentences, low, high)
            if cue.side == (AFTER if before else BEFORE):
                continue
            if before:
                far = read.word_at(cue.start) - last
                if with_other is None:
                    with_other = _comes_with(read, first)
                away = with_other and not (
                    cue.name in _OUTCOMES and _group_of(read, first, last, cue)
                )
            else:
                far = first - read.word_at(cue.end - 1)
                away = cue.name not in _WHOLE_SENTENCE and _led_away(read, cue, first)
            if not away and clause:
                loose = 0 if far <= cue.reach else 1
            elif not away and sentence and far <= cue.reach:
                if not before and _begins_anew(read, first):
                    continue
                loose = 1
            elif before and not clause and _goes_on(read, first, cue):
                loose = 1
            else:
                continue
        if halted and not stops and _speaks_for(read, cue, end):
            continue
        worth = LIMIT_WORTH[cue.strength][loose]
        if worth > best[0]:
            best = (worth, cue)
    return best


def _as_such(read, first, last):
    """Whether `treatment` at words `first` to `last` is treatment as such: not `treatment with X`,
    `treatment of Y by X`, `X treatment`."""
    if any(b == first - 1 for _, b, _ in read.spots):
        return False
    for i in range(last + 1, min(last + 8, len(read.low))):
        if read.parted(read.clauses, read.words[last].end, read.words[i].start):
            break
        if read.low[i] in ("with", "by", "using"):
            return False
    return True


def _said_none(read, cue, first):
    """Whether the `no` a cue opens with is said of the thing itself: `no X is of proven benefit`."""
    k = first - 1
    while k > 0 and (read.low[k] in _PLAIN_BEFORE or read.low[k] in _KINDS_OF):
        k -= 1
    return k >= 0 and read.low[k] == "no" and read.words[k].start == cue.start


def _group_of(read, first, last, cue):
    """Whether what `cue` tells is the outcome of those given the thing: `patients given X did no
    better`, not `patients given X were not helped by Y`."""
    k = first - 1
    while k > 0 and (read.low[k] in _PLAIN_BEFORE or read.low[k] in ("with", "to", "by")):
        k -= 1
    between = (read.words[last].end, cue.start)
    return (
        k >= 0
        and read.low[k] in _GIVEN
        and not _MARK_RE.search(read.text, *between)
        and not any(last < a and read.words[b].end <= cue.start for a, b, _ in read.spots)
    )


def _fails_after(read, cue):
    """Whether the clause of `cue` goes on to say that nothing came of it."""
    return any(
        c.start > cue.end
        and c.name in _OUTCOMES
        and not read.parted(read.clauses, cue.end, c.start)
        for c in read.cues
    )


def _begins_anew(read, first):
    """Whether the clause of the thing at word `first` is an instruction of its own: `avoid Y, and
    measure X`."""
    i = bisect.bisect_left(read.clauses, read.words[first].start)
    if not i:
        return False
    start = read.word_at(read.clauses[i - 1]) + 1
    while start < first and read.low[start] in ("and", "or", "so", "but", "then", "instead"):
        start += 1
    return start < first and read.low[start] in _DOING


def _goes_on(read, first, cue):
    """Whether a later clause goes on about the thing at word `first`: it is what the claim is about,
    and nothing else is named before the cue (`X …; in old age it may not be needed`); or the clause
    opens with a word that stands for it (`X or Y …. Both are to be avoided in …`)."""
    i = bisect.bisect_left(read.clauses, cue.start)
    start, at = read.clauses[i - 1] if i else 0, read.words[first].start
    if start <= at:
        return False
    if read.acts[:1] == [first] and not any(
        start < read.words[a].start < cue.start for a in read.acts
    ):
        return True
    opens = read.word_at(start) + 1
    while opens < len(read.low) - 1 and read.low[opens] in ("and", "or", "so", "but", "yet"):
        opens += 1
    j = bisect.bisect_left(read.sentences, start)
    return read.low[opens] in _STANDS_FOR and at >= (read.sentences[j - 1] if j else 0)


def _speaks_for(read, cue, end):
    """Whether `stopping X` at `cue` is itself what the clause speaks against: `stopping X is to be
    avoided`, `no evidence for stopping X`."""
    for c in read.cues:
        if c.name == "stopped" or c.strength < 2:
            continue
        after = c.start > end and c.side != AFTER and not read.parted(read.clauses, end, c.start)
        if after or (
            c.end <= cue.start
            and c.side != BEFORE
            and not read.parted(read.clauses, c.end, cue.start)
        ):
            return True
    return False


# The item a demand belongs to. `own`: the labels of its condition, those under it included; `title`:
# those its topic names; `words`: the stems of the plain words that name it; `on`: the claims on it;
# `filed`: how each sub-topic of the bank stands to it (_stands_to); `stands`: the topic names no
# condition (palliative care, transfusion), so what is filed under it is on its patients
_Case = collections.namedtuple("_Case", "own title words on filed stands")
# One thing asked for, as it is looked for. `beside`: the demand's other parts, but the other actions
# joined to it (`joined`: `measure X and Y`), which are no circumstance of it; `telling`: those that
# say which use or patients are meant; `labels`: {label: how it names the part}; `given`: `no drug`
# limits it too
_Asked = collections.namedtuple("_Asked", "part beside joined telling labels given")


def _stands_to(name, sid, topic):
    """How a sub-topic of the bank stands to an item on `sid` of `topic`: a key of LIMIT_NEAR."""
    if name == sid:
        return "own"
    if topic is None:
        return "far"
    if name == topic or (name.startswith(topic) and name[len(topic) :].isalpha()):
        return "topic"
    return "field" if name.split("-")[0] == topic.split("-")[0] else "far"


def limit_links(bank, labels, sid, *blueprints):
    """[(claim number, link)] of the bank's links on an action that one of `labels` names, {(label, whether it is
    to be stopped)}, asked for in an item of `sid` or of another sub-topic of its topic (#942): those of
    `sid` first, the newest first."""
    topic = (limit_case(sid, *blueprints) or (None,))[0]
    rows = [
        (n, link, _stands_to(on, sid, topic))
        for on, links in bank.links_on_action.items()
        for n, link in links
        if {(x, "stop" in link) for x in link.get("subjects") or []} & set(labels)
    ]
    rows = [x for x in rows if x[2] in ("own", "topic")]
    order = {x["id"]: k for k, x in enumerate(links_newest([link for _, link, _ in rows]))}
    rows.sort(key=lambda x: (x[2] != "own", order[x[1]["id"]]))
    return [(n, link) for n, link, _ in rows]


class LimitSearch:
    """What a bank (an open BankIndex) holds against demands: ask one after another (`against`), what
    was read for one is kept for the next. `index`: SubjectIndex; `blueprints`: where an item's
    sub-topic is looked up, the learner's own first."""

    def __init__(self, bank, index, *blueprints):
        self.bank, self.names, self.blueprints = bank, LimitNames(index), blueprints
        self._holding, self._read, self._cases, self._short = {}, {}, {}, {}

    def holding(self, phrases):
        """The claims whose statement holds one of `phrases`. An abbreviation that many hold is
        looked up as it is written: folded, ORS is the word `or`."""
        key = tuple(phrases)
        if key not in self._holding:
            some = [p for p in key if p not in self.names.short]
            found = self.bank.holding("says", some) if some else set()
            for p in key:
                if p in self.names.short:
                    found |= self._written(p)
            self._holding[key] = found
        return self._holding[key]

    def _written(self, phrase):
        if phrase not in self._short:
            found = self.bank.holding("says", [phrase])
            if len(found) * LIMIT_CHECKED > self.bank.total:
                names = self.names.short[phrase]
                found &= set().union(*(self.bank.written(name) for name in sorted(names)))
            self._short[phrase] = found
        return self._short[phrase]

    def read(self, n):
        if n not in self._read:
            self._read[n] = _Read(self.bank.claim(n), self.names)
        return self._read[n]

    def case(self, sid):
        """The item a demand belongs to (_Case)."""
        if sid not in self._cases:
            topic, labels, title, words, plain = _case_names(sid, self.names, self.blueprints)
            # a disease the list lacks is known by the words of its topic's name
            on = self.holding(self.names.phrases(labels) if labels else plain)
            on = on | self.bank.tagged(labels)
            filed = [_stands_to(name, sid, topic) for name in self.bank.sub_names]
            stands = not labels and bool(title or not on)
            if stands:
                own = {k for k, how in enumerate(filed) if how in ("own", "topic")}
                on = {n for n, k in enumerate(self.bank.sub_of) if k in own}
            self._cases[sid] = _Case(frozenset(labels), title, words, on, filed, stands)
        return self._cases[sid]

    def near(self, n, case):
        """Where claim `n` stands to the case: one of LIMIT_NEAR."""
        filed, on = case.filed[self.bank.sub_of[n]], n in case.on
        if on and filed in ("own", "topic"):
            both = LIMIT_NEAR["both"]
            return (LIMIT_NEAR[filed][0], both[1]) if case.stands else both
        return LIMIT_NEAR["condition" if on else filed]

    def note(self, n, sid, on):
        """What is said of claim `n`, which a link says limits `on`, asked for in `sid`, in the form of those
        that `against` finds by their words; `says` is empty where the claim has no such words."""
        statement = self.bank.claim(n)["statement"]
        cues = cues_of(plain_text(statement))
        best = max(cues, key=lambda c: c.strength) if cues else None
        said = statement[best.start : best.end] if best else ""
        near = self.near(n, self.case(sid))[0]
        return {"on": on, "says": " ".join(said.split())[:LIMIT_SAYS], "near": near}

    def parts(self, demand, case):
        """The parts of a demand for this case, each with the claims that hold it."""
        parts, out = demand_parts(demand, self.names), []
        for p in parts:
            phrase = not p.labels and not p.under and len(p.words) > 1
            if not phrase or self.holding(_asked_as(p.words)):
                out.append(p)
                continue
            for w in p.words:  # no claim has the phrase: word by word
                one = DemandPart([w], [], p.action, None)
                one.stops, one.tests, one.aside = p.stops, p.tests, p.aside
                one.gives, one.group = p.gives, p.group
                out.append(one)
        for p in out:
            p.own = _is_own(p, case.own, case.words)
            labels = p.labels + self.names.under(p.labels)
            p.held = self.holding(self.names.phrases(labels) if labels else _said_as(p))
            if p.condition:
                p.held = p.held | self.bank.tagged(labels)
            p.weight = min(6, max(1, (self.bank.total // max(1, len(p.held))).bit_length()))
            if not labels and p.words[0].low in _MEASURED:  # `the vancomycin level`
                p.held, p.weight = self.holding([(w,) for w in sorted(_MEASURED)]), 6
            if p.labels and not p.condition:  # `anticoagulant` counts for a demand on apixaban
                over = [
                    x
                    for x in self.names.over(p.labels)
                    if x not in LIMIT_GENERAL and x not in LIMIT_WIDE and not limit_condition(x)
                ]
                p.held = p.held | self.holding(self.names.phrases(over))
        return out

    def _asked_for(self, parts):
        """The parts of a demand that are looked for, what is asked for before the circumstances."""
        total = self.bank.total

        def rare(p, one_in):
            return bool(p.held) and len(p.held) <= max(LIMIT_FEW, total // one_in)

        def thing(p):
            return bool(p.labels or p.under) and not p.own and not set(p.labels) & LIMIT_MANNER

        first = [p for p in parts if thing(p) and p.action and not p.condition]
        if any(not set(p.labels) <= LIMIT_BARE for p in first):
            first = [p for p in first if not p.labels or not set(p.labels) <= LIMIT_BARE]
        named = any(not p.general for p in first)
        plain = [p for p in parts if not p.labels and not p.under and not p.own]
        plain = [p for p in plain if p.words[0].low not in _ORGANS]
        first += [p for p in plain if p.action and rare(p, 1000 if named else 100)]
        if not named:  # a drug that neither the list nor the bank knows
            first += [p for p in plain if p.action and not p.held]
        rest = [p for p in parts if thing(p) and p not in first and not p.general]
        if first:  # `vitamin K (INR 6)`
            rest = [p for p in rest if not p.aside]
        if named:  # `omeprazole for the ulcer`; but `ultrasound to look for liver cancer`
            rest = [p for p in rest if not p.condition]
        rest += [p for p in plain if not p.action and rare(p, 1000 if named else 200)]
        if not first and not rest:
            first = [p for p in parts if thing(p)]
        return first + rest

    def _names_of(self, part):
        """{label: how it names the part} for LIMIT_NAMED: its own, what is under and over it."""
        out = dict.fromkeys(part.labels, "own")
        for x in self.names.under(part.labels):
            out.setdefault(x, "under")
        for x, far in self.names.over(part.labels).items():
            if x in LIMIT_WIDE or x in _NO_CLASS or far > 3:
                continue
            if x == "antibiotic" or (x not in LIMIT_GENERAL and not limit_condition(x)):
                out.setdefault(x, "over")
            elif x in LIMIT_GENERAL:
                out.setdefault(x, "general")
        return out

    def _given(self, part, others):
        """Whether a part is something a patient is given, which `no drug` limits: no test, no
        referral, as the subject list has it; and a plain word only when it is said to be given and is
        all the demand asks for."""
        if part.tests:
            return False
        if part.labels:
            over = set(self.names.over(part.labels))
            if "electrolyte" in over and not part.gives:  # measured as often as given
                return False
            return not (_NO_TREATMENT & set(part.labels) or _TESTS & over)
        alone = not any(p.action and (p.labels or p.under) for p in others)
        return part.action and part.gives and (alone or bool(part.under))

    def _asking(self, part, parts, asked, case):
        others = [p for p in parts if p is not part]
        joined = [
            p for p in others if part.action and p.action and p in asked and p.group != part.group
        ]
        beside = [p for p in others if p not in joined]
        telling = [
            p
            for p in beside
            if not p.general
            and not (p.own and set(p.labels) & case.title)
            and (p.labels or p.under or len(p.held) <= max(LIMIT_FEW, self.bank.total // 50))
        ]
        return _Asked(
            part, beside, joined, telling, self._names_of(part), self._given(part, others)
        )

    def _holders(self, asked, case):
        """{claim: how it names the part, at best} of every claim worth a look."""
        out = {}
        if asked.part.labels:
            for how in ("own", "under", "over", "general"):
                names = self.names.phrases([x for x, h in asked.labels.items() if h == how])
                for n in self.holding(names) if names else ():
                    out.setdefault(n, how)
        else:
            out = dict.fromkeys(self.holding(_said_as(asked.part)), "own")
        if asked.given:  # `no drug helps`, and what is said of treating the condition as such
            none = self.holding([(a, b) for a in ("no", "other", "any") for b in _NO_DRUG])
            treating = [x for x in ("treatment", "drug") if x in self.names.words]
            for n in none | (self.holding(self.names.phrases(treating)) & case.on):
                out.setdefault(n, "none")
        return out

    def _promising(self, asked, case):
        """[(claim, where it stands to the case, what it holds of the rest of the demand)] of the claims
        to read, the most promising first."""
        part, out = asked.part, {False: [], True: []}
        for n, how in self._holders(asked, case).items():
            mark = self.bank.limits[n]
            strength = mark % CUE_TURNED
            if part.stops and mark >= CUE_TURNED:
                strength = 3
            if not strength:
                continue
            near = self.near(n, case)
            tells = any(n in p.held for p in asked.telling)
            if near[1] < _CASE_NEAR and any(n in p.held for p in asked.beside if p.condition):
                near = LIMIT_NEAR["condition"]
            least = 0  # how near it must be: the less it says of the very thing, the nearer
            if part.general and asked.telling and not tells:
                least = _CASE_OWN
            elif how == "general":
                least = _CASE_NEAR if tells else _CASE_OWN
            elif how == "none" or ((part.general or how == "over") and not tells):
                least = _CASE_NEAR
            if near[1] < least:
                continue
            extra = min(LIMIT_BESIDE, 2 * sum(p.weight for p in asked.beside if n in p.held))
            promise = near[1] + extra + LIMIT_NAMED[how] + 9 * strength
            out[how == "none"].append((-promise, n, near, extra))
        some, none = sorted(out[False])[:LIMIT_LOOK], sorted(out[True])[:LIMIT_LOOK_NONE]
        return [x[1:] for x in some + none]

    def _where(self, read, asked):
        """[(first word, last word, how it names the part)] of a part in a claim."""
        out, labels, part = [], asked.labels, asked.part
        if not part.labels:
            for name in [part.words] + part.alike:
                out += [(i, i + len(name) - 1, "own") for i in _places(name, read.words)]
            out = sorted(set(out))
        for first, last, found in read.spots:
            how = [labels[x] for x in found if x in labels]
            ill = not part.condition and all(map(limit_condition, found))
            # prophylactic antibiotics are antibiotics; heparin-induced thrombocytopenia is no heparin
            if not how and last > first and not ill:
                inside = read.words[first : last + 1]
                kindless = any(w.low in _KINDLESS for w in inside)
                how = [
                    labels[x]
                    for x in self.names.over(found)
                    if x in labels
                    and (kindless or labels[x] != "over")
                    and any(_places(name, inside) for name in self.names.words[x])
                ]
            if how:
                out.append((first, last, max(how, key=LIMIT_NAMED.get)))
            elif asked.given and set(found) & {"drug", "treatment"}:
                out.append((first, last, "none"))
        return out

    def _said_of(self, read, asked, own):
        """(worth, first word, cue, how it names the part) of what a claim says most against it, or
        None. `own`: the claim is on the case's condition."""
        best, labels = None, asked.part.labels
        good = bool(_MADE_GOOD & (set(labels) | set(self.names.over(labels))))
        for first, last, how in self._where(read, asked):
            worth, cue = _bearing(read, first, last, asked.part.stops, how != "none", own, good)
            if not worth or (how in ("general", "none") and worth < LIMIT_WORTH[2][0]):
                continue
            rank = (how != "none", worth, LIMIT_NAMED[how])
            if best is None or rank > best[0]:
                best = (rank, (worth, first, cue, how))
        return best and best[1]

    def _of_part(self, asked, case, others):
        """What limits one thing asked for: [(rank, claim number, note, words)], the best first. A claim
        that limits it in other patients only is put in `others`."""
        out, part = [], asked.part
        for n, near, extra in self._promising(asked, case):
            read = self.read(n)
            said = self._said_of(read, asked, n in case.on)
            if said is None:
                continue
            worth, first, cue, how = said
            if self._other_patients(read, n, how, near, case, asked):
                others.add(n)
                continue
            if part.general and asked.telling and not any(n in p.held for p in asked.telling):
                # the general word alone: only what limits it as such, not another use of it
                other = read.low[first - 1] if first else ""
                if how != "own" or worth < LIMIT_WORTH[3][1] or other in _ORGANS:
                    continue
                worth -= LIMIT_ALONE
            score = near[1] + extra + LIMIT_NAMED[how] + worth
            score -= 6 * (not part.action) + 6 * part.condition + 4 * part.general
            if part.labels and self._in_own_words(read, part):
                score += LIMIT_OWN_WORD
            says = " ".join(read.claim["statement"][cue.start : cue.end].split())[:LIMIT_SAYS]
            note = {"on": part.name, "says": says, "near": near[0]}
            out.append((score, n, note, read.said_words(cue)))
        out.sort(key=lambda x: (-x[0], x[1]))
        return out

    def _in_own_words(self, read, part):
        """Whether a claim names a part in the demand's word or by the label itself: a label may be
        shared by several drugs, and what is said of melatonin is not said of zopiclone."""
        names = [part.words] + [self.names.words[x][0] for x in part.labels if self.names.words[x]]
        return any(_places(name, read.words) for name in names)

    @staticmethod
    def _other_patients(read, n, how, near, case, asked):
        """Whether a claim from another branch speaks of other patients than the case's."""
        more = asked.telling + asked.joined
        shares = any(n in p.held for p in more if p.words[0].low not in _ORGANS)
        if (how != "none" and near[1] >= _CASE_NEAR) or shares:
            return False
        named = {x for p in asked.beside if p.condition for x in p.labels}
        return any(
            limit_condition(x) and not (x in case.own or x in named or x in LIMIT_WIDE)
            for _, _, found in read.spots
            for x in found
        )

    def against(self, demand, sid):
        """What limits `demand`, of an item on sub-topic `sid`: {"labels": those of what was looked for, and of
        the classes it is one of, each with whether it is to be stopped (limit_links), "looked_for": the names
        of what was looked for, "nothing_for": those of them that no claim limits, "condition": what was not, as the
        item's own condition, "rows": [(claim number,
        {"on", "says", "near"}, the words of the sentence that limits)], the best first, "others": how
        many limit it in other patients only}."""
        case = self.case(sid)
        parts = self.parts(demand, case)
        asked = self._asked_for(parts)
        ranked, others, nothing = [], set(), []
        for part in asked:
            found = self._of_part(self._asking(part, parts, asked, case), case, others)
            if not found:
                nothing.append(part.name)
            for k, (score, n, note, words) in enumerate(found):
                ranked.append((-(score - LIMIT_STEP * k), k, n, note, words))
        ranked.sort(key=lambda x: x[:3])
        rows, seen = [], set()
        for _, _, n, note, words in ranked:
            if n not in seen:
                seen.add(n)
                rows.append((n, note, words))
        return {
            "labels": {
                (label, bool(p.stops))
                for p in asked
                for label, how in self._names_of(p).items()
                if how in ("own", "over")
            },
            "looked_for": [p.name for p in asked],
            "nothing_for": nothing,
            "condition": [p.name for p in parts if p.own],
            "rows": rows,
            "others": len(others - seen),
        }


# ---------------------------------------------------------------- other text that names what a demand asks for
#
# What the examiner sets aside must not come back by another sentence of the round (#938): a block written
# for another element, a step, the note on the mechanism; in the round of #936 the advice stood in the
# block of another element. Such text is found by name: the demand is read as for the search, less the
# condition of its case, and the text as strictly as a claim. A name says nothing of what the text does with
# the thing, so what is found is flagged for a reader and never taken out; rather one too many, so only
# `test`, `treatment` and the like need what the demand says beside them. No bank is needed.
#
# A card is held back by it, so there a name is not enough (`asks_for`): the card has to ask for the thing,
# by a verb that governs it or by saying that it is indicated. One on how the result is read, on a dose, or
# that says what the limiting claim says, asks for nothing.


# plain words that say what is done or to whom, and are no thing to find
_NAMES_NOTHING = _set_of(
    "him her them patient patients man woman person relatives family explain restrict limit advise inform"
    " discuss encourage offending"
)


def _words_together(demand, own):
    """A demand that names no subject as one part: its words, two thirds of which name it. `own`: the stems
    of the plain words of its case."""
    words = [w for w in limit_words(_ROLE_RE.sub("", demand)) if not _idle(w) and w.stem not in own]
    if not words:
        return []
    part = DemandPart(words, [], True, None)
    part.enough = max(1, -(-2 * len(words) // 3))
    return [part]


def _idle(w):
    low = w.low
    if low in SEARCH_STOP or low in _EMPTY or low in _CIRCUMSTANCE or low in _NAMES_NOTHING:
        return True
    return low.isdigit() or len(low) < 2 or low in ("up", "follow") or bool(_verb(low))


# the verbs that, in front of a thing, tell the reader to do it
_TELLS_TO_DO = _set_of(
    "order measure repeat request obtain perform check screen monitor give start begin prescribe arrange refer"
    " admit insert continue add treat offer send transfuse follow use consider stop hold withhold avoid switch"
    " change reduce increase transfer discharge intubate include includes ordering measuring repeating requesting"
    " obtaining checking monitoring giving starting adding"
)
_TO_DO_RE = re.compile(
    r"\b(?:should|must|(?<!the )(?<!a )(?<!no )needs?(?!\s+(?:for|of)\b)|ha(?:s|ve)\s+to)\b"
    r"|\b(?:ought\s+to|requires?|warrants?|look\s+for)\b"
    r"|\b(?:recommends?|advises?|advocates?)\b|\bguidelines?\s+(?:suggest|call\s+for|favou?r|endorse|prefer)s?\b"
    r"|\b(?:is|are|be)\s+(?:\w+ly\s+)?(?:recommended|indicated|needed|required|warranted|advised|repeated"
    r"|ordered|requested|checked|obtained|given|started|done|performed|included"
    r"|measured(?!\s+(?:in|by|with|as|from)\b))\b"
    r"|\b(?:first|next|best|preferred|recommended|initial|standard)[\s-]+(?:[\w-]+\s+){0,2}?(?:tests?|steps?"
    r"|investigations?|treatments?|therapy|therapies|drugs?|agents?|options?|choice|action|measure|imaging|scan"
    r"|examination|approach|management|modality)\b|\bfirst-line\b|\bof\s+choice\b"
    r"|\bpart\s+of\s+(?:the|every|any)\b",
    re.I,
)
_TOLD_CLAUSE_RE = re.compile(r"[.;:]\s+|,\s+(?=(?:and|or|then|but)\b)")


class DemandNames:
    """Finds what a demand asks for, by its names, in other text. `index`, `blueprints`: LimitSearch's."""

    def __init__(self, index, *blueprints):
        self.names, self.blueprints = LimitNames(index), blueprints

    def asked(self, demand, sid):
        """[(a part of what `demand` asks for, of an item on `sid`; the parts beside it)]: each thing it
        names; the general word or the plain one where it names no other. Where it is read as no action
        (`follow-up chest X-ray at six weeks`, to the list a name of a disease), the things that it
        names all the same, else its words together. [] when it says nothing to look for."""
        _, own, _, words, _ = _case_names(sid, self.names, self.blueprints)
        parts = [
            p for p in demand_parts(demand, self.names) if not _is_own(p, frozenset(own), words)
        ]
        some = [p for p in parts if p.action and not p.condition]
        some = [p for p in some if len(p.words) > 1 or p.words[0].low not in _ORGANS]
        some = [p for p in some if not set(p.labels) & LIMIT_MANNER]
        named = {p.group for p in some if (p.labels or p.under) and not p.general}
        some = [p for p in some if (p.labels or p.under) and not p.general or p.group not in named]
        some = [p for p in some if p.labels or {w.low for w in p.words} - _NAMES_NOTHING]
        if not some:
            some = [p for p in parts if p.labels and not p.condition and not p.general]
        if not some:
            return [(p, []) for p in _words_together(demand, words)]
        return [(p, [q for q in parts if q is not p]) for p in some]

    def found(self, asked, text):
        """The names of those of `asked` that `text` names, in its order."""
        words = limit_words(text)
        spots = {x for _, _, labels in self.names.spots(words) for x in labels}

        def names(part):
            if part.labels:
                return bool(self._labels(part) & spots)
            runs = [part.words] + part.alike
            held = sum(any(_same_word(w, x) for x in words) for w in part.words)
            return any(_places(run, words) for run in runs) or held >= part.enough

        def bare(part):
            return bool(part.labels) and set(part.labels) <= LIMIT_BARE

        return [
            part.name
            for part, beside in asked
            if names(part) and (not (bare(part) and beside) or any(map(names, beside)))
        ]

    def _labels(self, part):
        """The labels that name a part: its own, those under it, and the class it is of."""
        over = {
            x
            for x, far in self.names.over(part.labels).items()
            if far <= 3
            and not (x in LIMIT_WIDE or x in _NO_CLASS or x in LIMIT_GENERAL or limit_condition(x))
        }
        return set(part.labels) | set(self.names.under(part.labels)) | over

    def asks_for(self, asked, text, does=False):
        """Whether `text` tells the reader to do one of `asked`: in one clause with it, a verb of doing before
        it with no circumstance between (`give dranol when torvin is high` asks for dranol), or words that
        say it is to be done. Never where the text limits it. `does`: the text is known to be on whether or
        when it is done."""
        if cues_of(plain_text(text)):
            return False
        if does:
            return True
        for clause in _TOLD_CLAUSE_RE.split(text):
            for part, beside in asked:
                if self.found([(part, beside)], clause) and self._told(part, clause):
                    return True
        return False

    def _told(self, part, clause):
        words = limit_words(clause)
        first = [k for k, w in enumerate(words) if self._in_name(part, words, k)]
        if not first:
            return bool(_TO_DO_RE.search(clause))
        for k in range(first[0]):
            verb = words[k].low if words[k].low in _TELLS_TO_DO else None
            between = {w.low for w in words[k + 1 : first[0]]}
            if verb and not (between & _CIRCUMSTANCE and verb not in _VERBS_TO):
                return True
        return bool(_TO_DO_RE.search(clause))

    def _in_name(self, part, words, k):
        if not part.labels:
            return any(_same_word(w, words[k]) for w in part.words)
        n, labels = self.names.at(words, k)
        return bool(n and set(labels) & self._labels(part))

    def nearer(self, asked, text, aside, counted):
        """How much nearer `text` is to one of the actions `counted` on a thing of `asked` than to the one
        set aside, by the other words it shares (`on admission`, `before discharge`): above 0 nearer, 0 as
        near; None when none of them is on that thing."""
        names = {w.stem for part, _ in asked for w in part.words}

        def stems(x):
            return {w.stem for w in limit_words(x) if w.low not in SEARCH_STOP} - names

        mine = stems(text)
        shared = [len(mine & stems(x)) for x in counted if self.found(asked, x)]
        return max(shared) - len(mine & stems(aside)) if shared else None


# ---------------------------------------------------------------- whether a text tells its reader to do something
#
# A sentence of the teaching or a card, for the list that the round's checker rules on (#941, advice.py). By closed
# lists of words, from one comma to the next, and **rather one too many**: one that is listed for nothing costs a line.
# It gives advice when a part of it
#
#   orders           a verb of doing stands in front, or after an `and`: `Repeat it before discharge`
#   says it is done  `should`, `is given`, `is stopped`, `the first test`, `part of the work-up`
#   plans            names something with the patient's going home or his next visit: `a level before discharge
#                    shows that it falls`
#   is in a plan     under a lead-in that announces one (`Plan:`), or in a model answer, which says what to do:
#                    there a test, a drug or a step that is named is enough (demand_asks)
#
# and never by a part that says no (_ASKS_NOT_RE). To stop a drug is something to
# do, though the bank's claims are read by it as a limit (_STOPS_RE). A threshold, a mechanism or a dose has none of
# these. `acts_of` tells what is asked for beyond a first time: to repeat it, to stop it. So
# `repeat torvin` is more than `measure torvin`, and `dranol is given twice a day` no more than `start dranol`.

_ORDER_VERBS = (
    "order|measure|repeat|request|obtain|perform|do|check|recheck|screen|monitor|follow|give|start|begin|restart"
    "|resume|prescribe|arrange|refer|admit|insert|continue|add|treat|offer|send|take|transfuse|use|try|consider|stop"
    "|hold|withhold|withdraw|discontinue|switch|change|replace|reduce|increase|raise|halve|double|titrate|taper|correct"
    "|transfer|discharge|intubate|ask|keep|choose|involve|examine|look|exclude|confirm|assess|vaccinate|restrict"
    "|infuse|inject|get|weigh|ensure|remember|include|prefer|seek|secure|establish|initiate|administer|evaluate|identify|apply"
    "|maintain|adjust|combine|substitute|delay|postpone|immuni[sz]e|counsel|encourage|deliver|make\\s+sure"
)
# these are names as often (`Rest comes first`, `Lower doses`): an order only with what follows one
_ORDER_NAMES = (
    "test|scan|image|plan|book|place|rest|drain|load|draw|lower|wait|aim|review|call|rule"
)
_ORDERS_RE = re.compile(
    r"(?:\A\W*|[.;:,(]\s+|\b(?:and|then|so|or)\s+)(?:(?:and|or|then|so|but|also|first|next|always|now)\s+)*"
    r"(?:(?:%s)\s+(?!(?:of|in|is|are|was|were|has|have|had|can|may|means?|results?|accuracy|values?|times?)\b)"
    r"|(?:%s)\s+(?=(?:the|an?|his|her|their|him|them|it|for|with|to|at|out|until|every|each|both|all)\b))"
    % (_ORDER_VERBS, _ORDER_NAMES),
    re.I,
)
_IS_DONE = r"\b(?:is|are|be)\s+(?:(?:then|also|still|best|first|now|often|\w+ly)\s+)?(?:%s)\b"
_IS_DONE_RE = re.compile(  # beside _TO_DO_RE; not `is raised`, `is reduced`, which may be a finding
    _IS_DONE
    % "continued|switched|titrated|added|used|treated|monitored|followed|referred|admitted|discharged|transfused"
    "|scanned|screened|tested|drained|removed|replaced|taken|sent|called|asked|shown|told|taught"
    "|managed|combined|investigated|suggested|recommended|restarted|initiated|administered|offered|considered|preferred"
    "|placed|performed|done|given|evaluated|assessed|examined|excised|corrected|restricted|chosen|reasonable|justified"
    + r"|\b(?:calls?\s+for|cornerstone|mainstay|gold\s+standard|(?:we|guidelines?)\s+use)\b"
    r"|\bwork-?\s?up\b[^.;,]*\bincludes?\b|\bsuggested\s+(?:\w+\s+)?treatment\b",
    re.I,
)
# a part with one of these asks for nothing: `it is not needed here`. Another word of a limit does not take the advice
# away: `torvin should be given only to those with a rash` tells to give it
_ASKS_NOT_RE = re.compile(
    r"\b(?:not|no|nor|never|neither|cannot|avoid(?:ed|ing)?|without|against|contra-?indicated|unnecessary|needless"
    r"|optional|rarely|seldom|little|nothing|unlikely)\b|n't\b",
    re.I,
)
# a no in its condition is none to the advice: `is given if there is no rash`
_ON_CONDITION_RE = re.compile(r"\b(?:if|when|where|who|whose|unless|until|even)\b.*", re.I)
# and these say no and mean yes
_NO_MEANS_YES_RE = re.compile(
    r"\b(?:do\s+not|don't|never|must\s+not|should\s+not)\s+(?:forget|omit|miss|skip|delay|withhold)\b"
    r"|\b(?:never|no\s+(?:one|patient)|do\s+not|don't)\b[^.;]*\b(?:without|until|before)\b",
    re.I,
)
_STOPS_RE = re.compile(
    r"(?:\A\W*|\b(?:and|then|so|or)\s+)(?:stop|hold|withhold|withdraw|discontinue|taper|pause)\s+(?!(?:of|in)\b)|"
    + _IS_DONE % "stopped|held|withheld|withdrawn|discontinued|tapered|paused",
    re.I,
)
_GOING_HOME_RE = re.compile(
    r"\b(?:before|at|on|after|until)\s+(?:the\s+|his\s+|her\s+|their\s+)?(?:discharge|follow-?\s?up|next\s+visit)\b"
    r"|\bbefore\s+(?:he|she|they|the\s+patient)\s+(?:goes|go|leaves?)\b",
    re.I,
)
_PLAN_RE = re.compile(
    r"\b(?:plan|work-?\s?up|management|treatment|follow-?\s?up|discharge|orders?|next\s+steps?|to\s+do|do)\W*\Z",
    re.I,
)
_ACTS = {  # what is asked for beyond a first time
    "again": "repeat(?:ed)?|again|re-?check(?:ed)?|re-?measured?|serial|another|second(?!-)|monitor(?:ed|ing)?"
    "|follow-?\\s?up",
    "going home": _GOING_HOME_RE.pattern,
    "stop": "stop(?:ped)?|hold|held|withhold|withheld|withdrawn?|discontinued?|taper(?:ed)?|paused?|omit(?:ted)?",
    "change": "switch(?:ed)?|changed?|replaced?|increased?|raised?|reduced?|lower(?:ed)?|halved?|doubled?|add(?:ed)?",
}
_ACTS = {act: re.compile(r"\b(?:%s)\b" % rx, re.I) for act, rx in _ACTS.items()}


# the parts of a fact key that make its card one on whether or when a thing is done. Those of CARD_WHEN may as well be
# on when something happens (`torvin/timing`: it peaks on day three): of advice the card's own words decide then
CARD_WHEN = frozenset(("timing", "when", "interval", "frequency"))
CARD_DOES = frozenset(
    (
        *("indication", "indications", "timing", "when", "repeat", "interval", "frequency"),
        *("monitoring", "follow-up", "first-line", "first-test", "choice", "test-of-choice"),
        *("workup", "work-up"),
    )
)


# advice for others than the patient of the item, or for a later turn of his illness: `right when the rash is absent`.
# It neither stands nor falls with what his item asks for
_FOR_OTHERS_RE = re.compile(
    r"\b(?:right|correct|used|given|needed|indicated|kept)\s+(?:only\s+)?(?:when|if|for|in)\b|\b(?:if|unless|should\s+he)\b"
    r"|\b(?:in|for)\s+(?:those|patients?|people|someone|anyone)\s+(?:who|with|without|on)\b",
    re.I,
)
# what such a sentence of a model answer states is a fact, though it names a test or a drug
_STATES_RE = re.compile(
    r"\b(?:peaks?|rises?|falls?|lasts?|means?|reflects?|causes?|inhibits?|blocks?|binds?|lowers?|raises?|reaches"
    r"|has|have|is\s+(?:raised|low|high|normal|positive|negative|a|an)|are\s+(?:raised|low|high|normal))\b",
    re.I,
)


def for_others(text):
    """Whether what a text advises is for other patients than its item's, or for when something else happens."""
    return bool(_FOR_OTHERS_RE.search(text))


def acts_of(text):
    """What a text asks for beyond doing a thing once: some of _ACTS."""
    return {act for act, rx in _ACTS.items() if rx.search(text)}


def text_advises(text, names, plan=False):
    """Whether a text tells its reader to do something (the comment above). `plan`: it stands in a model answer, or
    what brings it in announces a plan (`announces_plan`). `names`: LimitNames (demand_names)."""
    for said in re.split(r"[.;:,]\s+", text):
        if _STOPS_RE.search(said) or _NO_MEANS_YES_RE.search(said):
            return True
        if not _ASKS_NOT_RE.search(_ON_CONDITION_RE.sub("", said)) and (
            any(rx.search(said) for rx in (_ORDERS_RE, _TO_DO_RE, _IS_DONE_RE, _GOING_HOME_RE))
            or plan
            and not _STATES_RE.search(said)
            and demand_asks(said, names)
        ):
            return True
    return False


def announces_plan(text):
    """Whether a heading or a lead-in says that what follows is to be done: `Plan:`, `The work-up:`."""
    return bool(_PLAN_RE.search(re.sub(r"[*_#:]+", " ", text or "").strip()))
