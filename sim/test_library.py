#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The ten-document test library (issue #261): generated documents for a simulated round.

    python3 sim/test_library.py FOLDER
    python3 evidence_index.py library FOLDER --out WORK/library.jsonl.gz --today 2026-12-08

writes ten Markdown documents into FOLDER, each named after a guideline tag of the default
blueprint, so that `evidence_index.py library` indexes them under that tag. Two are on the topics
of the round `sim/simulate.py init --persona strong --today 2026-12-08` plans (febrile
neutropenia, HEME-08a; pericarditis, CARD-07a), four are their neighbours (an older edition, the
outpatient and fungal guidance, cardio-oncology) and four are other guidelines whose words
overlap (troponin, colchicine, vancomycin, one hour, beta-lactam), so that ranking is tested too.
With `--rows` it also writes their recommendation tables as rows (`_rows/`, issue #273), so that
the index has rows and the build writes topic cards for the round's decision points.

The text is written for this test: no guideline's wording, structured as a guideline is
(abbreviations, sections, recommendation tables with class and level). The figures follow what
the guidelines of those tags are generally known to say, but nothing here is a source: a claim
settled from this library in a simulation measures the index, not the evidence. Like a real
library, the folder and its index are never committed; FOLDER should be outside the repository
(or under sim/runs/, which git ignores).
"""

import argparse
import json
import os
import sys

NOTE = (
    "_Generated test document for clinical-cme simulations (issue #261). Written for the test, "
    "modelled on the topics of the guideline its name gives; not that guideline's text and not "
    "clinical guidance._"
)

DOCUMENTS = {
    "ESMO FN 2016": """
# Management of febrile neutropenia: clinical practice guideline (test document, 2016)

## Abbreviations

ANC, absolute neutrophil count; CISNE, Clinical Index of Stable Febrile Neutropenia; CRP,
C-reactive protein; ESBL, extended-spectrum beta-lactamase; FN, febrile neutropenia; G-CSF,
granulocyte colony-stimulating factor; MASCC, Multinational Association for Supportive Care in
Cancer; MRSA, meticillin-resistant Staphylococcus aureus; VRE, vancomycin-resistant enterococci.

## 1. Definitions

Febrile neutropenia is an oral temperature above 38.3 °C once, or above 38.0 °C on two readings
an hour apart, in a patient whose absolute neutrophil count is below 0.5 x 10^9/L or expected to
fall below it. Profound neutropenia is a count below 0.1 x 10^9/L.

## 2. Initial assessment

History and examination look for a focus: the skin, the catheter exit site and tunnel, the
mouth, the perineum, the lungs. Two sets of blood cultures are drawn, one from each lumen of a
central venous catheter and one peripherally, before the first dose, without delaying it.
Urine culture, chest radiograph and lactate are taken as the presentation directs.

## 3. Risk assessment

The MASCC index scores burden of illness (no or mild symptoms 5, moderate symptoms 3), no
hypotension 5, no chronic obstructive pulmonary disease 4, solid tumour or no previous fungal
infection 4, no dehydration 3, outpatient at onset of fever 3 and age under 60 years 2. A score
of 21 or more identifies a patient at low risk of serious complications. CISNE can be added for
apparently stable patients with solid tumours.

| Recommendation | Class | Level |
|---|---|---|
| Assess every patient with FN with the MASCC index; a score of 21 or more is low risk | I | B |
| Low-risk patients able to take oral drugs, near the hospital, with a carer: outpatients | II | B |
| Oral outpatient therapy: amoxicillin-clavulanate with ciprofloxacin | II | B |

## 4. Empirical antibacterial therapy

Empirical broad-spectrum antibiotics are given as soon as febrile neutropenia is recognised,
and within one hour of presentation; delay is associated with higher mortality, above all in
sepsis. In high-risk patients the first regimen is intravenous monotherapy with an
antipseudomonal beta-lactam: piperacillin-tazobactam, cefepime or a carbapenem (meropenem,
imipenem-cilastatin). A carbapenem is preferred where ESBL-producing organisms are common or the
patient is known to carry them. An aminoglycoside is added in septic shock or where resistant
Gram-negative organisms are likely.

| Recommendation | Class | Level |
|---|---|---|
| Start empirical antibiotics within 1 hour of presentation with FN | I | A |
| Use antipseudomonal beta-lactam monotherapy as the initial regimen in high-risk FN | I | A |
| Add an aminoglycoside in haemodynamic instability or suspected resistant Gram-negative infection | II | B |

### 4.1 Gram-positive cover

Vancomycin (or another agent active against resistant Gram-positive cocci) is not part of the
standard initial regimen. It is added when there is a suspected catheter-related infection,
skin or soft-tissue infection, pneumonia, known colonisation with MRSA, haemodynamic
instability, or Gram-positive cocci in a blood culture before identification. It is stopped
after 48 to 72 hours when no resistant Gram-positive organism is found.

| Recommendation | Class | Level |
|---|---|---|
| Do not add vancomycin routinely to the initial empirical regimen | III | A |
| Add Gram-positive cover for catheter-related or skin infection, pneumonia, MRSA, shock | II | B |

### 4.2 Doses (adults, normal renal function)

| Agent | Dose |
|---|---|
| Piperacillin-tazobactam | 4.5 g intravenously every 6 to 8 hours |
| Cefepime | 2 g intravenously every 8 hours |
| Meropenem | 1 g intravenously every 8 hours |
| Imipenem-cilastatin | 500 mg intravenously every 6 hours |
| Vancomycin | loading dose by weight, then by levels |

## 5. Persistent fever

In a patient who remains febrile but stable after 72 hours, the regimen is not changed for the
fever alone. Change is guided by a new focus, a positive culture or clinical deterioration.
Persistent fever beyond four to six days in a high-risk patient calls for CT of the chest and
serum galactomannan, and antifungal therapy is considered.

## 6. Neutropenic enterocolitis

Fever, abdominal pain and diarrhoea in a neutropenic patient with bowel-wall thickening on CT.
Treatment is bowel rest, fluids and antibiotics covering anaerobes and Gram-negative organisms
(piperacillin-tazobactam or a carbapenem). Surgery is reserved for perforation, persistent
bleeding after correction of coagulopathy, or clinical deterioration despite treatment.

## 7. Duration

In a patient without a documented infection, antibiotics can be stopped after 72 hours of
apyrexia with clinical stability, whatever the neutrophil count. Documented infections are
treated for the duration their site and organism need.
""",
    "IDSA ASCO FN outpatient 2018": """
# Outpatient management of fever and neutropenia in adults treated for malignancy (test document, 2018)

## Abbreviations

ASCO, American Society of Clinical Oncology; FN, fever and neutropenia; IDSA, Infectious Diseases
Society of America; MASCC, Multinational Association for Supportive Care in Cancer.

## Summary of recommendations

### Timing

Patients with fever and neutropenia receive the first dose of empirical antibiotics within one
hour after triage. Clinicians assess the patient fully, but the first dose is not delayed for
the assessment or for imaging.

### Risk assessment

Clinical judgement and a validated tool (the MASCC index; CISNE for patients with solid tumours
who look well) identify patients at low risk. A MASCC score of 21 or more, without other risk
factors, suggests a patient who may be managed as an outpatient.

### Outpatient therapy

Oral therapy for low-risk patients is a fluoroquinolone with amoxicillin-clavulanate (or with
clindamycin in penicillin allergy). Patients who received fluoroquinolone prophylaxis are not
given a fluoroquinolone for outpatient therapy. Patients stay in hospital or in an observation
unit for at least four hours before discharge, and are reviewed within 24 hours.

### Who returns

Persistent fever after two to three days, a new focus, intolerance of oral therapy or any sign
of instability calls for admission.
""",
    "ESCMID-ECMM-ERS aspergillosis 2017": """
# Diagnosis and management of Aspergillus diseases (test document, 2017)

## Abbreviations

BAL, bronchoalveolar lavage; CT, computed tomography; GM, galactomannan; IA, invasive
aspergillosis; TDM, therapeutic drug monitoring.

## Diagnosis in haematological patients

In a neutropenic patient with fever persisting despite broad-spectrum antibiotics, a chest CT
is done early. Nodules with a halo sign suggest angioinvasive mould infection. Serum
galactomannan is measured twice weekly in patients not on mould-active prophylaxis; an index
of 0.5 or more in serum, or 1.0 or more in BAL fluid, supports the diagnosis.

## Pre-emptive and empirical strategies

The pre-emptive (diagnostic-driven) strategy starts antifungal treatment on CT findings or a
positive galactomannan, rather than on fever alone. Empirical therapy for fever alone remains an
option where diagnostic tests are not available quickly.

## Treatment

Voriconazole or isavuconazole is the first-line treatment of invasive aspergillosis.
Voriconazole needs therapeutic drug monitoring and has many interactions through CYP3A4, CYP2C9
and CYP2C19. Liposomal amphotericin B is the alternative.
""",
    "ESC myocarditis and pericarditis 2025": """
# Management of myocarditis and pericarditis: guidelines (test document, 2025)

## Abbreviations

CMR, cardiac magnetic resonance; CRP, C-reactive protein; ECG, electrocardiogram; EMB,
endomyocardial biopsy; IL-1, interleukin-1; IMPS, inflammatory myopericardial syndrome; NSAID,
non-steroidal anti-inflammatory drug; P-gp, P-glycoprotein.

## 1. Inflammatory myopericardial syndromes

Pericarditis, myopericarditis, perimyocarditis and myocarditis are presented as one spectrum of
inflammatory myopericardial syndrome, from inflammation of the pericardium alone to inflammation
of the myocardium alone.

## 2. Acute pericarditis

### 2.1 Diagnosis

Acute pericarditis is diagnosed with at least two of: pericarditic chest pain (sharp, better
sitting forward); a pericardial rub; new widespread ST-segment elevation or PR depression on the
ECG; a new or worsening pericardial effusion. Raised CRP and pericardial enhancement on CMR
support the diagnosis.

### 2.2 Triage

Features that predict a poor outcome or a specific cause call for admission and further
work-up: fever above 38 °C, a subacute onset over days or weeks, a large pericardial effusion
or tamponade, failure to respond to an NSAID within one week, myocardial involvement (raised
troponin, new left ventricular dysfunction), immunosuppression, trauma and oral anticoagulant
therapy. A patient without these features can be managed as an outpatient.

| Recommendation | Class | Level |
|---|---|---|
| Admit acute pericarditis with high-risk features (myocardial involvement, raised troponin) | I | B |
| Manage low-risk acute pericarditis as an outpatient, with review after one week | I | B |

### 2.3 Treatment

Aspirin or an NSAID at full anti-inflammatory dose, with gastric protection, is first-line,
tapered once symptoms resolve and CRP is normal. Colchicine is added: 0.5 mg twice daily, or
0.5 mg once daily in patients under 70 kg, for 3 months in a first episode. Exercise is
restricted until symptoms resolve and CRP, ECG and echocardiogram are normal, for at least one
month in non-athletes.

| Recommendation | Class | Level |
|---|---|---|
| Aspirin or an NSAID with gastric protection as first-line therapy | I | A |
| Colchicine in addition to aspirin or an NSAID, for 3 months in acute pericarditis | I | A |
| Low-dose corticosteroids when aspirin, NSAIDs and colchicine fail or cannot be used | IIa | C |

### 2.4 Colchicine: dose and interactions

Colchicine is cleared by CYP3A4 and by P-glycoprotein. Strong inhibitors of either
(clarithromycin, ketoconazole, ritonavir, ciclosporin) raise its levels: avoid the combination
or reduce the dose, and reduce it in chronic kidney disease.

## 3. Recurrent pericarditis

Recurrence is a new episode after a symptom-free interval of four to six weeks. Colchicine is
continued for 6 months with aspirin or an NSAID. Corticosteroids are second-line, at low to
moderate dose and with a slow taper, because they favour further recurrence. In recurrence with
raised CRP that depends on corticosteroids and has not responded to colchicine, an IL-1 blocker
(anakinra or rilonacept) is recommended.

| Recommendation | Class | Level |
|---|---|---|
| Colchicine for 6 months in recurrent pericarditis | I | A |
| Corticosteroids as second-line therapy in recurrence, at low to moderate dose | IIa | B |
| An IL-1 blocker in recurrence with raised CRP, steroid dependence, colchicine failure | I | B |

## 4. Myocarditis

### 4.1 Diagnosis

CMR establishes the diagnosis in most stable patients. EMB is recommended in fulminant
presentations, in heart failure with ventricular arrhythmia or heart block, and where a
treatable form (giant-cell, eosinophilic, sarcoid) is suspected.

### 4.2 Return to exercise and sport

After myocarditis, competitive sport and strenuous exercise are avoided for at least one month.
Return is decided individually, after normalisation of biomarkers, left ventricular function,
and the absence of arrhythmia on Holter monitoring and exercise testing; the former fixed period
of three to six months is no longer required for every patient.

| Recommendation | Class | Level |
|---|---|---|
| Restrict strenuous exercise and competitive sport for at least 1 month after myocarditis | I | C |
| Individual return to sport after myocarditis, guided by biomarkers, imaging and Holter | IIa | C |
""",
    "ESC pericardial 2015": """
# Diagnosis and management of pericardial diseases: guidelines (test document, 2015)

## Abbreviations

CRP, C-reactive protein; ECG, electrocardiogram; NSAID, non-steroidal anti-inflammatory drug.

## Acute pericarditis

Diagnosis rests on two of four criteria: pericarditic chest pain, a rub, new widespread ST
elevation or PR depression, and a new or worsening effusion. Major predictors of a poor
prognosis are fever above 38 °C, subacute onset, a large effusion or tamponade and failure of
aspirin or NSAIDs after at least one week; minor predictors are myopericarditis,
immunosuppression, trauma and oral anticoagulants.

Colchicine 0.5 mg once daily (under 70 kg) or twice daily (70 kg or more) is added to aspirin or
an NSAID for 3 months in a first episode, and for 6 months in recurrence.

## Myopericarditis and sport

Athletes with myopericarditis avoid competitive sport for six months from the onset. Athletes
with pericarditis alone return when the disease is no longer active, at least three months
after onset in the guideline's expert opinion.
""",
    "ESC cardio-oncology 2022": """
# Cardio-oncology: guidelines (test document, 2022)

## Abbreviations

CMR, cardiac magnetic resonance; ICI, immune checkpoint inhibitor; MDT, multidisciplinary team.

## Immune checkpoint inhibitor myocarditis

Suspected ICI myocarditis (raised troponin, ECG changes, arrhythmia) is managed by stopping the
inhibitor and starting high-dose methylprednisolone, 500 to 1000 mg daily for three to five
days, as soon as the diagnosis is likely, before the work-up is complete. CMR and, where
uncertain, endomyocardial biopsy confirm it. Steroid-refractory cases are discussed with the
MDT for second-line immunosuppression.

## Baseline assessment

Patients starting an ICI have an ECG and troponin at baseline; troponin is measured again
during the first weeks of treatment in those at high risk.
""",
    "ESC ACS 2023": """
# Management of acute coronary syndromes: guidelines (test document, 2023)

## Abbreviations

ACS, acute coronary syndrome; ECG, electrocardiogram; hs-cTn, high-sensitivity cardiac
troponin; NSTE-ACS, non-ST-elevation acute coronary syndrome; PCI, percutaneous coronary
intervention; STEMI, ST-elevation myocardial infarction.

## Diagnosis

A 12-lead ECG within 10 minutes of first medical contact. ST elevation in two contiguous leads
with reciprocal depression points to STEMI; widespread concave ST elevation with PR depression
and no reciprocal change points to pericarditis instead. A rise or fall of hs-cTn with a value
above the 99th centile defines myocardial injury; the 0 h/1 h algorithm rules out or rules in
NSTE-ACS.

## Long-term therapy

Low-dose colchicine (0.5 mg once daily) may be considered to reduce cardiovascular events after
ACS, particularly when other risk factors are controlled (class IIb, level A). Avoid it with
strong CYP3A4 or P-glycoprotein inhibitors.

## Timing of invasive strategy

Primary PCI within 120 minutes of diagnosis in STEMI; an early invasive strategy within 24 hours
in NSTE-ACS with high-risk criteria.
""",
    "ESC endocarditis 2023": """
# Management of endocarditis: guidelines (test document, 2023)

## Abbreviations

CIED, cardiac implantable electronic device; IE, infective endocarditis; MRSA,
meticillin-resistant Staphylococcus aureus; MSSA, meticillin-susceptible Staphylococcus aureus.

## Empirical therapy

Community-acquired native-valve IE: ampicillin with ceftriaxone or (flu)cloxacillin and
gentamicin. Healthcare-associated IE or prosthetic-valve IE early after surgery: vancomycin or
daptomycin with gentamicin and rifampicin. Vancomycin is dosed by weight and adjusted to trough
levels or area under the curve.

## Catheter-related bacteraemia and IE

Staphylococcus aureus bacteraemia related to a central venous catheter calls for removal of the
catheter and echocardiography; transoesophageal echocardiography when transthoracic is
negative and suspicion remains.

## Antibiotic duration

Native-valve IE: 4 to 6 weeks. Prosthetic-valve IE: at least 6 weeks. Partial oral treatment
can be considered in stable patients after at least 10 days of intravenous therapy.
""",
    "ESC AF 2024": """
# Management of atrial fibrillation: guidelines (test document, 2024)

## Abbreviations

AF, atrial fibrillation; DOAC, direct oral anticoagulant; ECG, electrocardiogram; VKA, vitamin K
antagonist.

## Anticoagulation

Oral anticoagulation is recommended for patients with clinical AF at raised thromboembolic risk;
a DOAC is preferred to a VKA except in mechanical valves and moderate to severe mitral stenosis.
Drug interactions through P-glycoprotein and CYP3A4 (for example clarithromycin, verapamil,
dronedarone) change DOAC levels and are reviewed at each visit.

## Rate and rhythm control

Beta-blockers, diltiazem or verapamil, or digoxin control the rate. Early rhythm control is
considered within 12 months of diagnosis in selected patients. Catheter ablation is first-line
in paroxysmal AF when the patient prefers it.

## AF after surgery and in acute illness

AF in sepsis or after non-cardiac surgery is common and often transient; anticoagulation is
considered after weighing the bleeding risk.
""",
    "SSC 2026": """
# Surviving sepsis: international guidelines for sepsis and septic shock (test document, 2026)

## Abbreviations

ICU, intensive care unit; MAP, mean arterial pressure; MRSA, meticillin-resistant
Staphylococcus aureus.

## Antimicrobials

In possible septic shock or a high likelihood of sepsis, antimicrobials are given immediately,
ideally within one hour of recognition. Where sepsis is possible without shock, a rapid
assessment of up to three hours is allowed before antimicrobials are started.

For adults at high risk of multidrug-resistant organisms, two Gram-negative agents are used
empirically. Empirical MRSA cover is added in patients at high risk of MRSA. Beta-lactams are
given by prolonged infusion for maintenance after an initial bolus, for example
piperacillin-tazobactam 4.5 g over three to four hours every 6 to 8 hours.

## Haemodynamics

Norepinephrine is the first-line vasopressor, aiming at a MAP of 65 mmHg. Balanced crystalloids
are preferred for resuscitation.

## Neutropenic patients

Patients with neutropenic sepsis follow these recommendations together with the guidance on
febrile neutropenia of their specialty.
""",
}


def write(folder):
    """Write the ten documents into folder; return their paths."""
    os.makedirs(folder, exist_ok=True)
    paths = []
    for tag, body in DOCUMENTS.items():
        path = os.path.join(folder, tag.replace("/", " ") + ".md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(NOTE + "\n" + body)
        paths.append(path)
    return paths


TABLE_HEAD = "| Recommendation | Class | Level |"


def rows_of(body):
    """The recommendation rows of a test document, as a model's reading of its tables would give
    them (evidence_rows.ai_rows: page, section, text, class, level): each `## ` section counts as a
    page (a Markdown document has none), and the class "II" of the documents modelled on ESMO's
    grading is given as "IIa", the nearest ESC class the reader takes."""
    rows, page, section, in_table = [], 0, None, False
    for line in body.splitlines():
        if line.startswith("## "):
            page, section, in_table = page + 1, line[3:].strip(), False
        elif line.strip() == TABLE_HEAD:
            in_table = True
        elif in_table and line.startswith("|") and not line.startswith("|---"):
            text, cls, level = [c.strip() for c in line.strip("|").split("|")]
            cls = "IIa" if cls == "II" else cls
            rows.append(
                {
                    "page": max(page, 1),
                    "section": section,
                    "text": text,
                    "class": cls,
                    "level": level,
                }
            )
        else:
            in_table = in_table and line.startswith("|")
    return rows


def write_rows(folder):
    """The rows of each document with recommendation tables, where the library builder takes a
    model's rows (`_rows/<file's name>.ai.jsonl`, issue #268), so that its index, database and
    topic cards (issues #266, #271) have rows to give (issue #273). Returns their paths."""
    out = os.path.join(folder, "_rows")
    os.makedirs(out, exist_ok=True)
    paths = []
    for tag, body in DOCUMENTS.items():
        rows = rows_of(body)
        if not rows:
            continue
        path = os.path.join(out, tag.replace("/", " ") + ".ai.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        paths.append(path)
    return paths


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", help="where to write the documents (outside the repository)")
    ap.add_argument(
        "--rows",
        action="store_true",
        help="also write the documents' recommendation rows, as a model's reading (issue #273)",
    )
    args = ap.parse_args(argv)
    for path in write(args.folder) + (write_rows(args.folder) if args.rows else []):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
