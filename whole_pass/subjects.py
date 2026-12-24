# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Which drugs, classes, tests, devices and procedures a text names, found by script.

`named(text)` gives {name: kind}, each under one name: a plural as its singular, an abbreviation or
a second name as the first ("DOACs", "NOAC" as "direct oral anticoagulant"). `family(name)` adds
the classes a drug belongs to, so that what a guideline says of the class is found for the drug.

Drugs are known by the endings that the international non-proprietary names share and by a list of
common names that have none; classes, tests and devices by lists. A name of neither kind is missed:
what no subject is found for is shown to the reader all the same (`safety.py`), never passed over
in silence."""

import functools
import re

# (ending, the classes a drug that ends so belongs to); the first that fits decides
ENDINGS = (
    (r"\w{3,}pril", "ace inhibitor"),
    (r"\w{2,}sartan", "angiotensin receptor blocker"),
    (r"\w{2,}[aio]lol", "beta-blocker"),
    (r"\w{2,}dipine|diltiazem|verapamil", "calcium channel blocker"),
    (r"(?!nystatin|somatostatin|pentostatin|cilastatin|cystatin|bestatin)\w{3,}statin", "statin"),
    (r"\w{2,}gliflozin", "sglt2 inhibitor"),
    (r"\w{2,}gliptin", "dpp-4 inhibitor"),
    (r"\w{2,}glutide|exenatide|lixisenatide|tirzepatide", "glp-1 receptor agonist"),
    (r"\w{2,}(?:xaban|gatran)", "direct oral anticoagulant|anticoagulant"),
    (r"(?:enoxa|dalte|tinza|nadro|beti?a|bemi)parin", "low-molecular-weight heparin|heparin|anticoagulant"),
    (r"fondaparinux|danaparoid|argatroban|bivalirudin", "anticoagulant"),
    (r"warfarin|phenprocoumon|acenocoumarol", "vitamin k antagonist|anticoagulant"),
    (r"clopidogrel|prasugrel|ticagrelor|cangrelor|ticlopidine", "p2y12 inhibitor|antiplatelet"),
    (r"aspirin|dipyridamole|abciximab|tirofiban|eptifibatide", "antiplatelet"),
    (r"\w{2,}teplase|streptokinase|urokinase", "thrombolytic"),
    (r"(?:azi|clari|ery|roxi)thromycin", "macrolide|antibiotic"),
    (r"\w{2,}micin|tobramycin|amikacin|streptomycin|neomycin|kanamycin", "aminoglycoside|antibiotic"),
    (r"\w{2,}floxacin", "fluoroquinolone|antibiotic"),
    (r"\w{2,}cillin", "penicillin|beta-lactam|antibiotic"),
    (r"cef\w{3,}|cepha(?:lexin|zolin|dr\w+|mycin)", "cephalosporin|beta-lactam|antibiotic"),
    (r"\w{2,}penem", "carbapenem|beta-lactam|antibiotic"),
    (r"\w{2,}cycline", "tetracycline|antibiotic"),
    (r"\w{2,}zolid", "antibiotic"),
    (r"\w{3,}mycin|vancomycin|colistin|nitrofurantoin|co-trimoxazole|trimethoprim"
     r"|metronidazole|tinidazole|fidaxomicin|aztreonam|dapsone|rifampicin|isoniazid|ethambutol"
     r"|pyrazinamide|chloramphenicol", "antibiotic"),
    (r"\w{2,}(?:conazole|fungin)|amphotericin|flucytosine|terbinafine|nystatin", "antifungal"),
    (r"\w{2,}prazole", "proton pump inhibitor"),
    (r"\w{2,}(?:c[iy]clovir|navir|buvir|asvir|previr|tegravir|vudine|citabine|tenofovir)"
     r"|oseltamivir|zanamivir|remdesivir|foscarnet|ribavirin|entecavir|tenofovir|letermovir"
     r"|maraviroc|baloxavir", "antiviral"),
    (r"\w{2,}(?:quine|artemether|artesunate)|artemether|artesunate|atovaquone|proguanil"
     r"|lumefantrine|quinine", "antimalarial"),
    (r"\w{2,}(?:predniso(?:lo)?ne)|predniso(?:lo)?ne|hydrocortisone|dexamethasone|betamethasone"
     r"|budesonide|fluticasone|beclomet(?:h)?asone|triamcinolone|mometasone|clobetasol"
     r"|fludrocortisone|deflazacort", "corticosteroid"),
    (r"\w{2,}(?:azepam|azolam)", "benzodiazepine"),
    (r"\w{2,}(?:dronate|dronic acid)", "bisphosphonate"),
    (r"\w{2,}thiazide|indapamide|chlort(?:h)?alidone|metolazone", "thiazide|diuretic"),
    (r"furosemide|frusemide|torasemide|torsemide|bumetanide", "loop diuretic|diuretic"),
    (r"spironolactone|eplerenone|finerenone|canrenone", "mineralocorticoid receptor antagonist|diuretic"),
    (r"amiloride|triamterene|acetazolamide", "diuretic"),
    (r"(?:salbutam|albuter|terbutal|formoter|salmeter|indacater|vilanter|olodater)\w{2,3}", "beta agonist"),
    (r"\w{2,}tropium|glycopyrronium|glycopyrrolate|atropine|hyoscine", "antimuscarinic"),
    (r"\w{2,}profen|\w{2,}coxib|diclofenac|indomet(?:h)?acin|naproxen|ketorolac|piroxicam"
     r"|meloxicam|ibuprofen", "nsaid"),
    (r"morphine|oxycodone|hydrocodone|hydromorphone|codeine|tramadol|tapentadol|methadone"
     r"|buprenorphine|pethidine|\w*fentan[iy]l", "opioid"),
    (r"glibenclamide|glyburide|gliclazide|glimepiride|glipizide", "sulfonylurea"),
    (r"\w{2,}glitazone", "thiazolidinedione"),
    (r"citalopram|escitalopram|sertraline|paroxetine|fluoxetine|fluvoxamine", "ssri|antidepressant"),
    (r"venlafaxine|duloxetine|mirtazapine|bupropion|trazodone|\w{2,}triptyline", "antidepressant"),
    (r"haloperidol|olanzapine|quetiapine|clozapine|risperidone|aripiprazole|droperidol"
     r"|chlorpromazine|ziprasidone", "antipsychotic"),
    (r"valpro(?:ate|ic acid)|levetiracetam|phenytoin|fosphenytoin|carbamazepine|lamotrigine"
     r"|lacosamide|topiramate|phenobarbital|gabapentin|pregabalin|oxcarbazepine|brivaracetam",
     "antiseizure medicine"),
    (r"(?:lido|ligno|bupiva|ropiva|levobupiva|prilo|mepiva)caine", "local anaesthetic"),
    (r"amiodarone|dronedarone|flecainide|propafenone|ibutilide|dofetilide|vernakalant"
     r"|procainamide|quinidine|disopyramide|mexiletine", "antiarrhythmic"),
    (r"\w{2,}triptan|ergotamine", "triptan"),
    (r"\w{3,}lizumab|inflixim?mab|infliximab|adalimumab|golimumab|certolizumab|etanercept",
     "monoclonal antibody|biologic"),
    (r"(?:ipilim|nivol|pembroliz|atezoliz|durval|avel|cemipl|tremelim)\w*mab",
     "immune checkpoint inhibitor|monoclonal antibody"),
    (r"\w{3,}mab", "monoclonal antibody|biologic"),
    (r"\w{3,}cept", "biologic"),
    (r"\w{2,}citinib", "jak inhibitor|kinase inhibitor"),
    (r"\w{2,}(?:tinib|rafenib)", "kinase inhibitor"),
    (r"ciclosporin|tacrolimus|voclosporin", "calcineurin inhibitor|immunosuppressant"),
    (r"\w{2,}limus|azathioprine|mycophenolate|methotrexate|cyclophosphamide|leflunomide"
     r"|mercaptopurine|thioguanine", "immunosuppressant"),
    (r"\w{2,}(?:rubicin)", "anthracycline|chemotherapy"),
    (r"\w{2,}(?:platin|taxel)|vincristine|vinblastine|bleomycin|etoposide|fluorouracil"
     r"|bendamustine|melphalan|chlorambucil|fludarabine|cytarabine|dacarbazine|bortezomib",
     "chemotherapy"),
    (r"\w{2,}(?:denafil|dalafil)|avanafil", "pde5 inhibitor"),
    (r"\w{2,}sentan|macitentan", "endothelin receptor antagonist"),
    (r"\w{2,}vaptan", "vasopressin antagonist"),
    (r"\w{2,}fibrate|gemfibrozil", "fibrate"),
    (r"\w{2,}curonium|suxamethonium|succinylcholine", "neuromuscular blocker"),
    (r"\w{2,}setron", "5-ht3 antagonist"),
    (r"noradrenaline|adrenaline|vasopressin|phenylephrine|dopamine|dobutamine|ephedrine"
     r"|milrinone|levosimendan|terlipressin|midodrine", "vasoactive drug"),
    (r"deferasirox|deferiprone|deferoxamine", "iron chelator"),
    (r"sulfasalazine|mesalazine", "aminosalicylate"),
)  # fmt: skip
PLAIN = re.findall(
    r"\S+",
    "metformin insulin digoxin digitalis lithium allopurinol febuxostat colchicine paracetamol"
    " glucagon levothyroxine liothyronine methimazole carbimazole propylthiouracil hydralazine"
    " nitroprusside minoxidil clonidine methyldopa doxazosin ivabradine vericiguat riociguat"
    " selexipag epoprostenol iloprost treprostinil sacubitril ranolazine nicorandil isosorbide"
    " nitroglycerin ezetimibe inclisiran niacin naloxone naltrexone nalmefene disulfiram"
    " acamprosate flumazenil propofol ketamine etomidate dexmedetomidine sevoflurane"
    " theophylline aminophylline montelukast magnesium potassium iron folate thiamine octreotide"
    " lanreotide somatostatin desmopressin cabergoline bromocriptine levodopa rasagiline"
    " selegiline amantadine rivastigmine donepezil galantamine memantine neostigmine"
    " pyridostigmine edrophonium baclofen tizanidine dantrolene edaravone riluzole tamoxifen"
    " letrozole anastrozole raloxifene teriparatide romosozumab calcitriol cinacalcet sevelamer"
    " patiromer lactulose metoclopramide domperidone prochlorperazine loperamide bismuth"
    " misoprostol oxytocin tranexamic hydroxycarbamide hydroxyurea thalidomide lenalidomide"
    " pomalidomide venetoclax interferon peginterferon eltrombopag romiplostim avatrombopag"
    " fingolimod siponimod ozanimod teriflunomide cladribine isotretinoin acitretin"
    " apremilast idarucizumab protamine nicotine varenicline testosterone oestrogen"
    " progesterone levonorgestrel tibolone finasteride tamsulosin mirabegron oxybutynin"
    " collagenase phentermine rasburicase mavacamten strontium acetylcholine saline crystalloid"
    " radioiodine sympathomimetic adenosine"
    " sucralfate cholestyramine colestyramine albumin heparin ivermectin praziquantel"
    " albendazole mebendazole bosutinib tolvaptan avacopan hydroxychloroquine",
)
# another name: the one it is counted under
SAME = {
    "doac": "direct oral anticoagulant",
    "noac": "direct oral anticoagulant",
    "vka": "vitamin k antagonist",
    "lmwh": "low-molecular-weight heparin",
    "low molecular weight heparin": "low-molecular-weight heparin",
    "ufh": "unfractionated heparin",
    "acei": "ace inhibitor",
    "ace-i": "ace inhibitor",
    "rasi": "renin-angiotensin inhibitor",
    "raas inhibitor": "renin-angiotensin inhibitor",
    "acei/arb": "ace inhibitor",
    "angiotensin-converting enzyme inhibitor": "ace inhibitor",
    "angiotensin converting enzyme inhibitor": "ace inhibitor",
    "converting enzyme inhibitor": "ace inhibitor",
    "arb": "angiotensin receptor blocker",
    "angiotensin ii receptor blocker": "angiotensin receptor blocker",
    "mra": "mineralocorticoid receptor antagonist",
    "aldosterone antagonist": "mineralocorticoid receptor antagonist",
    "ppi": "proton pump inhibitor",
    "calcium antagonist": "calcium channel blocker",
    "calcium-channel blocker": "calcium channel blocker",
    "calcium blocker": "calcium channel blocker",
    "ccb": "calcium channel blocker",
    "beta blocker": "beta-blocker",
    "β-blocker": "beta-blocker",
    "β blocker": "beta-blocker",
    "betablocker": "beta-blocker",
    "sglt-2 inhibitor": "sglt2 inhibitor",
    "sglt2i": "sglt2 inhibitor",
    "glp-1 ra": "glp-1 receptor agonist",
    "glp-1ra": "glp-1 receptor agonist",
    "glp1 receptor agonist": "glp-1 receptor agonist",
    "ici": "immune checkpoint inhibitor",
    "checkpoint inhibitor": "immune checkpoint inhibitor",
    "saba": "beta agonist",
    "laba": "beta agonist",
    "β2-agonist": "beta agonist",
    "β2 agonist": "beta agonist",
    "beta2-agonist": "beta agonist",
    "beta-agonist": "beta agonist",
    "beta2 agonist": "beta agonist",
    "lama": "antimuscarinic",
    "muscarinic antagonist": "antimuscarinic",
    "anticholinergic": "antimuscarinic",
    "ics": "corticosteroid",
    "glucocorticoid": "corticosteroid",
    "glucocorticosteroid": "corticosteroid",
    "steroid": "corticosteroid",
    "non-steroidal anti-inflammatory drug": "nsaid",
    "nonsteroidal anti-inflammatory drug": "nsaid",
    "non-steroidal anti-inflammatory": "nsaid",
    "acetylsalicylic acid": "aspirin",
    "asa": "aspirin",
    "acetaminophen": "paracetamol",
    "epinephrine": "adrenaline",
    "norepinephrine": "noradrenaline",
    "cyclosporine": "ciclosporin",
    "cyclosporin": "ciclosporin",
    "cyclosporine a": "ciclosporin",
    "rifampin": "rifampicin",
    "aminosalicylic acid": "mesalazine",
    "mesalamine": "mesalazine",
    "5-asa": "mesalazine",
    "thiamazole": "methimazole",
    "sulfamethoxazole": "co-trimoxazole",
    "tmp-smx": "co-trimoxazole",
    "cotrimoxazole": "co-trimoxazole",
    "trimethoprim-sulfamethoxazole": "co-trimoxazole",
    "trimethoprim/sulfamethoxazole": "co-trimoxazole",
    "gentamycin": "gentamicin",
    "clavulanate": "amoxicillin",
    "estrogen": "oestrogen",
    "glyceryl trinitrate": "nitroglycerin",
    "tpa": "alteplase",
    "rtpa": "alteplase",
    "rt-pa": "alteplase",
    "anticoagulation": "anticoagulant",
    "fibrinolytic": "thrombolytic",
    "nucleos(t)ide analogue": "antiviral",
    "nucleoside analogue": "antiviral",
    "radioactive iodine": "radioiodine",
    "ringer's lactate": "crystalloid",
    "renin-angiotensin blocker": "renin-angiotensin inhibitor",
    "renin-angiotensin system inhibitor": "renin-angiotensin inhibitor",
    "renin-angiotensin system blocker": "renin-angiotensin inhibitor",
    "renin-angiotensin-aldosterone inhibitor": "renin-angiotensin inhibitor",
    "ras inhibitor": "renin-angiotensin inhibitor",
    "ras blocker": "renin-angiotensin inhibitor",
    "mineralocorticoid antagonist": "mineralocorticoid receptor antagonist",
    "angiotensin-receptor blocker": "angiotensin receptor blocker",
    "bronchodilator": "beta agonist",
    "fibrinolysis": "thrombolysis",
    "antimicrobial": "antibiotic",
    "antibacterial": "antibiotic",
    "antiepileptic": "antiseizure medicine",
    "anticonvulsant": "antiseizure medicine",
    "antiseizure medication": "antiseizure medicine",
    "ivig": "immunoglobulin",
    "contrast agent": "contrast medium",
    "contrast media": "contrast medium",
    "contrast material": "contrast medium",
    "gadolinium": "contrast medium",
    "contraception": "contraceptive",
    "cocp": "contraceptive",
    "quinolone": "fluoroquinolone",
    "sulphonylurea": "sulfonylurea",
    "betalactam": "beta-lactam",
    "β-lactam": "beta-lactam",
    "k-binder": "potassium binder",
    "esa": "erythropoiesis-stimulating agent",
    "pde-5 inhibitor": "pde5 inhibitor",
    "phosphodiesterase type 5 inhibitor": "pde5 inhibitor",
    "phosphodiesterase-5 inhibitor": "pde5 inhibitor",
    "phosphodiesterase 5 inhibitor": "pde5 inhibitor",
    "magnetic resonance imaging": "mri",
    "cardiac magnetic resonance": "mri",
    "cmr": "mri",
    "computed tomography": "ct",
    "ct angiography": "ct",
    "ccta": "ct",
    "ctpa": "ct",
    "ultrasonography": "ultrasound",
    "echocardiogram": "echocardiography",
    "electrocardiogram": "ecg",
    "ekg": "ecg",
    "electrocardiography": "ecg",
    "chest radiograph": "x-ray",
    "radiograph": "x-ray",
    "radiography": "x-ray",
    "exercise testing": "exercise test",
    "stress testing": "stress test",
    "exercise ecg": "exercise test",
    "percutaneous coronary intervention": "pci",
    "coronary artery bypass grafting": "cabg",
    "implantable cardioverter defibrillator": "icd",
    "implantable cardioverter-defibrillator": "icd",
    "defibrillator": "icd",
    "crt": "cardiac resynchronization",
    "cardiac resynchronisation": "cardiac resynchronization",
    "non-invasive ventilation": "niv",
    "noninvasive ventilation": "niv",
    "bipap": "niv",
    "high-flow nasal cannula": "high-flow oxygen",
    "high-flow nasal oxygen": "high-flow oxygen",
    "hfnc": "high-flow oxygen",
    "hfno": "high-flow oxygen",
    "haemodialysis": "dialysis",
    "hemodialysis": "dialysis",
    "peritoneal dialysis": "dialysis",
    "renal replacement therapy": "dialysis",
    "kidney replacement therapy": "dialysis",
    "plasma exchange": "plasmapheresis",
    "radiation therapy": "radiotherapy",
}
KINDS = {
    "class": """
        direct oral anticoagulant|oral anticoagulant|anticoagulant|antiplatelet|heparin
        |unfractionated heparin|low-molecular-weight heparin|statin|opioid|benzodiazepine
        |corticosteroid|loop diuretic|thiazide|diuretic|antibiotic|macrolide|aminoglycoside
        |fluoroquinolone|penicillin|beta-lactam|cephalosporin|carbapenem|tetracycline
        |sulfonamide|antifungal|azole|antiviral|antimalarial|nsaid|nitrate|bisphosphonate
        |vaccine|live vaccine|immunoglobulin|chemotherapy|contraceptive|hormone replacement therapy
        |immunosuppressant|biologic|antipsychotic|antidepressant|ssri|antiseizure medicine
        |contrast medium|sulfonylurea|thrombolytic|antiarrhythmic|vasopressor|inotrope
        |antihistamine|laxative|triptan|anthracycline|erythropoiesis-stimulating agent
        |local anaesthetic|sedative|hypnotic|gliflozin|antimuscarinic|thiopurine|retinoid
        |beta-blocker|beta agonist|insulin analogue|monoclonal antibody|vasoactive drug
        |iron chelator|aminosalicylate|fibrate|thiazolidinedione""",
    "test": """
        mri|ct|pet|ecg|eeg|x-ray|ultrasound|echocardiography|biopsy|kidney biopsy|liver biopsy
        |lung biopsy|endomyocardial biopsy|skin biopsy|prostate biopsy|lumbar puncture|exercise test
        |stress test|breath test|skin test|patch test|provocation test|challenge test
        |suppression test|stimulation test|tolerance test|antigen test|antibody test|d-dimer
        |troponin|angiogram""",
    "device": """
        pacemaker|icd|cardiac resynchronization|catheter|urinary catheter|central venous catheter
        |arterial catheter|stent|mechanical valve|mechanical heart valve|prosthetic valve
        |prosthetic heart valve|biological valve|bioprosthesis|balloon pump
        |ventricular assist device|lvad|ecmo|niv|cpap|high-flow oxygen|insulin pump
        |nasogastric tube|feeding tube|chest tube|chest drain|compression stocking
        |intermittent pneumatic compression|vena cava filter|ivc filter|inhaler|spacer|nebuliser
        |tracheostomy|intrauterine device|cardiac implantable electronic device|vacuum device
        |ventricular drain""",
    "procedure": """
        pci|cabg|thrombolysis|ablation|cardioversion|dialysis|plasmapheresis|transfusion
        |radiotherapy|embolisation|embolization|ventilation|intubation|transplantation|tavi
        |oxygen therapy|bridging|electroconvulsive therapy|carotid sinus massage|vagal manoeuvre
        |parenteral nutrition|renal denervation""",
}
# a class that is itself part of a wider one
WIDER = {
    "low-molecular-weight heparin": ("heparin", "anticoagulant"),
    "unfractionated heparin": ("heparin", "anticoagulant"),
    "heparin": ("anticoagulant",),
    "direct oral anticoagulant": ("oral anticoagulant", "anticoagulant"),
    "vitamin k antagonist": ("oral anticoagulant", "anticoagulant"),
    "oral anticoagulant": ("anticoagulant",),
    "p2y12 inhibitor": ("antiplatelet",),
    "loop diuretic": ("diuretic",),
    "thiazide": ("diuretic",),
    "ace inhibitor": ("renin-angiotensin inhibitor",),
    "angiotensin receptor blocker": ("renin-angiotensin inhibitor",),
    "live vaccine": ("vaccine",),
    "insulin analogue": ("insulin",),
    "kidney biopsy": ("biopsy",),
    "liver biopsy": ("biopsy",),
}
# classes too wide for their drugs to be read together
WIDE = frozenset(
    re.split(
        r"\s*\|",
        """antibiotic|biologic|monoclonal antibody|chemotherapy|antiviral|antifungal|antimalarial
        |vasoactive drug|antidepressant|antipsychotic|antiseizure medicine|immunosuppressant
        |antiplatelet|anticoagulant|diuretic|kinase inhibitor|antiarrhythmic|beta-lactam""",
    )
)
KINDS = {" ".join(n.split()): k for k, text in KINDS.items() for n in text.split("|")}
# (ending, kind) of single words that no list names
SHAPES = (
    (r"\w{4,}(?:oscopy|ography|centesis)|spirometry|oximetry|densitometry", "test"),
    (r"\w{4,}(?:ectomy|plasty)", "procedure"),
)
# "X inhibitor" and the like are a class where X says which: a figure or a hyphen in it, or one of
# these words or endings
HEADS = r"(?:inhibitor|antagonist|agonist|blocker|binder|sequestrant|chelator)"
WHICH = re.compile(
    r".*\d.*|\w{2,}-\w[\w-]*|\w+ase|\w*(?:ergic|aldosterone|receptor|reuptake|channel|opioid|renin"
    r"|angiotensin|endothelin|vasopressin|dopamine|serotonin|histamine|leukotriene|calcineurin"
    r"|checkpoint|complement|neprilysin|thrombin|platelet|muscarinic|calcium|potassium|phosphate"
    r"|acid|nodal|neuromuscular|jak|btk|mek|braf|raf|alk|mtor|tnf|vegf|egfr|parp|ntrk|syk|fcrn|ace"
    r"|sglt|gnrh|cyp|p-gp|ras|maoi?|comt)\Z"
)
NOT_ONE = frozenset(
    re.findall(
        r"\S+",
        """methicillin cephalic cephalad concept cholesterol photography bibliography demography
    topography geography epidemiography percept intercept accept precept except tomography
    microscopy long-acting short-acting rapid-acting third-generation first-line""",
    )
)
WORD = re.compile(r"[^\W_](?:[\w/'-]*[^\W_])?|[.,;:!?()\[\]|=]")
LONGEST = 5  # words of a name at most


def _whole(pattern):
    return re.compile("(?:" + pattern + r")\Z")


_ENDINGS = [(_whole(p), tuple(c.split("|"))) for p, c in ENDINGS]
_SHAPES = [(_whole(p), k) for p, k in SHAPES]
_HEAD = _whole(HEADS)
_CLASS = {c for _, classes in _ENDINGS for c in classes}
_KNOWN = set(KINDS) | set(SAME) | set(PLAIN) | _CLASS
_LAST = {n.split()[-1] for n in _KNOWN if " " in n}


@functools.lru_cache(maxsize=None)
def _single(word):
    """The name a single word is, a plural as its singular; None where it names nothing."""
    for w in (
        word,
        word[:-1] if word.endswith("s") else "",
        word[:-2] if word.endswith("es") else "",
    ):
        if len(w) > 2 or w == "ct":
            if w in NOT_ONE:
                return None
            if w in _KNOWN or any(p.match(w) for p, _ in _ENDINGS + _SHAPES):
                return SAME.get(w, w)
    return None


@functools.lru_cache(maxsize=None)
def _phrase(words):
    """The name that several words make together, or None."""
    text = " ".join(words)
    for t in (text, text[:-1] if text.endswith("s") else text):
        if t in _KNOWN:
            return SAME.get(t, t)
    head = words[-1][:-1] if words[-1].endswith("s") else words[-1]
    if not _HEAD.match(head):
        return None
    if any(" ".join(words[k:-1] + (head,)) in _KNOWN for k in range(1, len(words) - 1)):
        return None  # "disease ACE inhibitor": the known name is found at its own place
    which = [w for w in words[:-1] if WHICH.match(w) and w not in NOT_ONE]
    return " ".join(words[:-1] + (head,)) if len(which) == len(words) - 1 <= 3 else None


@functools.lru_cache(maxsize=None)
def kind_of(name):
    if name in KINDS:
        return KINDS[name]
    if name in _CLASS or _HEAD.match(name.split()[-1]):
        return "class"
    return next((k for p, k in _SHAPES if p.match(name)), "drug")


@functools.lru_cache(maxsize=None)
def family(name):
    """The name, and the classes it belongs to, the nearest first."""
    out = [name]
    if kind_of(name) == "drug":
        out += next((c for p, c in _ENDINGS if p.match(name)), ())
    for x in list(out):
        out += [c for c in WIDER.get(x, ()) if c not in out]
    return tuple(out)


def group(name):
    """The class under which a name is read together with its like, or the name itself."""
    return next((c for c in family(name)[1:2] if c not in WIDE), name)


def plain(text):
    """A text with its hyphens as one sign, in small letters, for `names_in`."""
    for x in "\u2010\u2011\u2012\u2013":
        text = text.replace(x, "-")
    return text.lower()


@functools.lru_cache(maxsize=None)
def _parts(word):
    """The names in a word that is not one itself: "sacubitril/valsartan" names two drugs; of a
    word with a hyphen only its drugs count ("naltrexone-bupropion")."""
    out = {_single(x) for x in word.split("/")} if "/" in word else set()
    drugs = {_single(x) for x in re.split("[/-]", word)} if "-" in word else set()
    return frozenset(x for x in out | {d for d in drugs if d and kind_of(d) == "drug"} if x)


def names_in(text):
    """{name} of the subjects a text names: the longest name at each place."""
    words = WORD.findall(plain(text or ""))
    out, i = set(), 0
    while i < len(words):
        step = 1
        for n in range(min(LONGEST, len(words) - i), 1, -1):
            last = words[i + n - 1]
            one = last[:-1] if last.endswith("s") else last
            if last in _LAST or one in _LAST or _HEAD.match(one):
                got = _phrase(tuple(words[i : i + n]))
                if got:
                    out.add(got)
                    step = n
                    break
        else:
            got = _single(words[i])
            if got:
                out.add(got)
            elif words[i] not in NOT_ONE:
                out |= _parts(words[i])
        i += step
    return out


def named(text):
    """{name: kind} of the subjects a text names."""
    return {n: kind_of(n) for n in names_in(text)}
