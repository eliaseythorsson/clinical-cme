# Log, RHEUM-01b (colchicine with a CYP3A4 or P-gp inhibitor)

- Searches: 5
- Page fetches: 12 through the fetch tool (8 gave usable content, 4 did not), plus 5 direct downloads with curl that the session's network proxy refused.
- Total searches + fetches: 22

## How the pages were read

The fetch tool returns a reader model's answer about the page, not the raw page text. Every claim rests on such an answer from a page fetched in this session, and every anchor is a phrase the reader reported as copied from the page. I could not check any anchor against raw page text myself, because direct download was blocked for all hosts. The anchors therefore need a mechanical check before they are trusted.

## Pages that did not load

- https://pubmed.ncbi.nlm.nih.gov/27457514/ (EULAR abstract): stored copy held only a page shell, no abstract.
- https://pubmed.ncbi.nlm.nih.gov/20131255/ (AGREE trial abstract): browser check (reCAPTCHA) page.
- https://europepmc.org/article/MED/21480191 and https://europepmc.org/article/MED/20131255: site navigation only, no article content.
- Direct curl to dailymed.nlm.nih.gov, ard.bmj.com, pubmed.ncbi.nlm.nih.gov, europepmc.org and www.ebi.ac.uk: refused by the proxy (host not on the session's allowed list).
- The DailyMed label was read only to character 100000 of 112973; the unread tail was not needed.

## Pages used

- https://ard.bmj.com/node/227226 (EULAR 2016, full text), fetched twice
- https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=16d8e0f4-567d-4de1-ac25-6e2527f1d58e (US label), fetched twice
- https://www.accessdata.fda.gov/drugsatfda_docs/label/2009/022353lbl.pdf (Colcrys label 2009)
- https://www.medicines.org.uk/emc/product/6415/smpc/print (UK SmPC)
- https://academic.oup.com/cid/article-abstract/41/3/291/336398 (Hung 2005, abstract)
- https://pubmed.ncbi.nlm.nih.gov/21480191/ (Terkeltaub 2011, abstract)

## Open points on the claims

- c10: the UK SmPC table reports larger rises for the same interactions (clarithromycin about 297% Cmax and 339% AUC, ciclosporin about 324% and 317%, verapamil about 130% and 188%) than the US label's table 6. The two may express the change differently (ratio against percent increase). The item uses the US label figures only; the discrepancy is unresolved.
- c15: in the current DailyMed label the adverse event table's columns came through jumbled; the diarrhoea rates were taken from the 2009 FDA label PDF, where the reader matched columns by arm size. Placebo n is 59 in the safety table and 58 in the efficacy table.
- c7: the footnotes of the label's table 1 were not read.

## Facts wanted, no fetched source

- The AGREE trial's own publication (name, year, p values, severe diarrhoea rates): PubMed and Europe PMC did not load; the trial is described from the FDA label and is not named in the item.
- Subject numbers and per-drug figures from the Terkeltaub 2011 paper itself: only the abstract loaded, which gives neither.
- Whether the interaction studies were in healthy volunteers: not stated in any fetched answer, left out.
- How long after stopping the inhibitor colchicine may be given (the label's 14-day window): not read on a fetched page, left out.
- A figure for NSAID risk after a recent ulcer bleed, and for NSAIDs at an eGFR of 41: no source fetched; said qualitatively in the item.
- Corticosteroid versus colchicine or NSAID trial data for flares: not searched for.
- Whether clarithromycin could be exchanged within the eradication regimen so that colchicine becomes possible: no source fetched, left out.
- The ACR 2020 gout guideline's position on this interaction: not fetched.
- The EULAR text on colchicine prophylaxis with statins: read, but outside this decision point, so no claim was written.
