# Fetch survey: which listed hosts answer the shell reader

Made by `python3 maintain.py fetch-survey` on 2026-12-19 (issue #593, ADR 0038). Every address
was read through `scripts/fetch_source.py`, one request at a time. Host names, the
reader's outcome lines and counts only: no path, no DOI and no word of a page.

- Where: a cloud session started from the Claude app on the owner's paid individual plan, 2026-12-19 11:38 to 11:44 UTC, after he added the 84 entries of issue #593's list to "Allowed websites".
- Addresses asked: 188 (54 read).
- Entries of `hooks/fetch_hosts.txt`: 71; hosts that earned a place: 44; entries a
  learner adds: 44.
- Added by hand: the two rows of `shotuk.org`, asked by the same code and rules on 2026-12-24,
  13:01 UTC, in an agent's cloud session on the same account (#606). Nothing else was asked again.
- Addresses came from the plugin's data and the claims bank's sources; `front page`: the host's own.
- A host earns its place when a request to it was part of a run that ended `read:`
  with at least 600 characters (a shorter page is a front door, not content). Where
  the data names addresses of an entry, they decide: its front pages count only once
  one of them gave content.
- Marker: the longest word of the address's path, looked for in the page's text; for
  a DOI's landing page, the DOI.

## Listed hosts

| Entry | Host asked | Address from | Hosts requested | Outcome | Characters | Marker |
|---|---|---|---|---|---|---|
| `pubmed.ncbi.nlm.nih.gov` | `pubmed.ncbi.nlm.nih.gov` | checks | pubmed.ncbi.nlm.nih.gov | `not reached: pubmed.ncbi.nlm.nih.gov status 203` |  |  |
| `pubmed.ncbi.nlm.nih.gov` | `pubmed.ncbi.nlm.nih.gov` | checks | pubmed.ncbi.nlm.nih.gov | `not reached: pubmed.ncbi.nlm.nih.gov status 203` |  |  |
| `pubmed.ncbi.nlm.nih.gov` | `pubmed.ncbi.nlm.nih.gov` | front page | pubmed.ncbi.nlm.nih.gov | `read: pubmed.ncbi.nlm.nih.gov text/html 3646` | 3646 |  |
| `pmc.ncbi.nlm.nih.gov` | `pmc.ncbi.nlm.nih.gov` | checks | pmc.ncbi.nlm.nih.gov | `read: pmc.ncbi.nlm.nih.gov text/html 56552` | 56552 | yes |
| `ncbi.nlm.nih.gov` | `ncbi.nlm.nih.gov` | front page | ncbi.nlm.nih.gov | `read: ncbi.nlm.nih.gov text/html 2213` | 2213 |  |
| `ncbi.nlm.nih.gov` | `www.ncbi.nlm.nih.gov` | checks | www.ncbi.nlm.nih.gov → pmc.ncbi.nlm.nih.gov | `not reached: pmc.ncbi.nlm.nih.gov browser check` |  |  |
| `ncbi.nlm.nih.gov` | `www.ncbi.nlm.nih.gov` | front page | www.ncbi.nlm.nih.gov | `read: www.ncbi.nlm.nih.gov text/html 2213` | 2213 |  |
| `eutils.ncbi.nlm.nih.gov` | `eutils.ncbi.nlm.nih.gov` | front page | eutils.ncbi.nlm.nih.gov → www.ncbi.nlm.nih.gov | `not reached: www.ncbi.nlm.nih.gov browser check` |  |  |
| `dailymed.nlm.nih.gov` | `dailymed.nlm.nih.gov` | front page | dailymed.nlm.nih.gov | `read: dailymed.nlm.nih.gov text/html 4578` | 4578 |  |
| `europepmc.org` | `europepmc.org` | front page | europepmc.org | `not reached: europepmc.org status 403` |  |  |
| `ebi.ac.uk` | `ebi.ac.uk` | front page | ebi.ac.uk → www.ebi.ac.uk | `read: www.ebi.ac.uk text/html 3184` | 3184 |  |
| `ebi.ac.uk` | `www.ebi.ac.uk` | front page | www.ebi.ac.uk | `read: www.ebi.ac.uk text/html 3184` | 3184 |  |
| `ema.europa.eu` | `ema.europa.eu` | front page | ema.europa.eu → www.ema.europa.eu | `read: www.ema.europa.eu text/html 7331` | 7331 |  |
| `ema.europa.eu` | `www.ema.europa.eu` | front page | www.ema.europa.eu | `read: www.ema.europa.eu text/html 7331` | 7331 |  |
| `eur-lex.europa.eu` | `eur-lex.europa.eu` | checks | eur-lex.europa.eu | `not reached: eur-lex.europa.eu status 202` |  |  |
| `eur-lex.europa.eu` | `eur-lex.europa.eu` | front page | eur-lex.europa.eu | `not reached: eur-lex.europa.eu status 202` |  |  |
| `fda.gov` | `fda.gov` | front page | fda.gov → www.fda.gov | `not reached: www.fda.gov status 404` |  |  |
| `fda.gov` | `www.fda.gov` | front page | www.fda.gov | `read: www.fda.gov text/html 3823` | 3823 |  |
| `accessdata.fda.gov` | `accessdata.fda.gov` | front page | accessdata.fda.gov | `not reached: accessdata.fda.gov no answer` |  |  |
| `medicines.org.uk` | `medicines.org.uk` | front page | medicines.org.uk → www.medicines.org.uk | `read: www.medicines.org.uk text/html 2792` | 2792 |  |
| `medicines.org.uk` | `www.medicines.org.uk` | front page | www.medicines.org.uk | `read: www.medicines.org.uk text/html 2792` | 2792 |  |
| `nice.org.uk` | `nice.org.uk` | front page | nice.org.uk → www.nice.org.uk | `read: www.nice.org.uk text/html 4348` | 4348 |  |
| `nice.org.uk` | `www.nice.org.uk` | checks | www.nice.org.uk | `read: www.nice.org.uk text/html 3043` | 3043 | yes |
| `thinkkidneys.nhs.uk` | `thinkkidneys.nhs.uk` | front page | thinkkidneys.nhs.uk | `not allowed: thinkkidneys.nhs.uk` |  |  |
| `shotuk.org` | `shotuk.org` | front page | shotuk.org | `not allowed: shotuk.org` |  |  |
| `shotuk.org` | `www.shotuk.org` | front page | www.shotuk.org | `read: www.shotuk.org text/html 3480` | 3480 |  |
| `who.int` | `who.int` | front page | who.int → www.who.int | `read: www.who.int text/html 7017` | 7017 |  |
| `who.int` | `www.who.int` | bank | www.who.int | `read: www.who.int text/html 6525` | 6525 | yes |
| `aasld.org` | `aasld.org` | front page | aasld.org → www.aasld.org | `read: www.aasld.org text/html 5650` | 5650 |  |
| `aasld.org` | `www.aasld.org` | checks | www.aasld.org | `read: www.aasld.org text/html 3644` | 3644 | yes |
| `b-s-h.org.uk` | `b-s-h.org.uk` | front page | b-s-h.org.uk | `read: b-s-h.org.uk text/html 6756` | 6756 |  |
| `bsg.org.uk` | `bsg.org.uk` | front page | bsg.org.uk → www.bsg.org.uk | `read: www.bsg.org.uk text/html 10382` | 10382 |  |
| `bsg.org.uk` | `www.bsg.org.uk` | checks | www.bsg.org.uk | `read: www.bsg.org.uk text/html 3213` | 3213 | yes |
| `cpoc.org.uk` | `cpoc.org.uk` | checks | cpoc.org.uk | `read: cpoc.org.uk text/html 13379` | 13379 | yes |
| `ecco-ibd.eu` | `ecco-ibd.eu` | checks | ecco-ibd.eu | `read: ecco-ibd.eu text/html 5141` | 5141 | yes |
| `entnet.org` | `entnet.org` | front page | entnet.org → www.entnet.org | `read: www.entnet.org text/html 12988` | 12988 |  |
| `entnet.org` | `www.entnet.org` | checks | www.entnet.org | `read: www.entnet.org text/html 22425` | 22425 | yes |
| `escardio.org` | `escardio.org` | front page | escardio.org | `not reached: escardio.org no answer` |  |  |
| `escardio.org` | `www.escardio.org` | resources | www.escardio.org | `read: www.escardio.org text/html 16767` | 16767 |  |
| `escp.eu.com` | `escp.eu.com` | front page | escp.eu.com → www.escp.eu.com | `read: www.escp.eu.com text/html 23486` | 23486 |  |
| `escp.eu.com` | `www.escp.eu.com` | checks | www.escp.eu.com | `read: www.escp.eu.com text/html 25190` | 25190 | yes |
| `esmo.org` | `esmo.org` | checks | esmo.org → www.esmo.org | `not reached: www.esmo.org status 404` |  |  |
| `esmo.org` | `esmo.org` | front page | esmo.org → www.esmo.org | `read: www.esmo.org text/html 591` | 591 |  |
| `esmo.org` | `www.esmo.org` | checks | www.esmo.org | `not reached: www.esmo.org status 404` |  |  |
| `esmo.org` | `www.esmo.org` | checks | www.esmo.org | `not reached: www.esmo.org status 404` |  |  |
| `esmo.org` | `www.esmo.org` | front page | www.esmo.org | `read: www.esmo.org text/html 591` | 591 |  |
| `esvs.org` | `esvs.org` | checks | esvs.org | `read: esvs.org text/html 2607` | 2607 |  |
| `gi.org` | `gi.org` | checks | gi.org | `read: gi.org text/html 17700` | 17700 | yes |
| `goldcopd.org` | `goldcopd.org` | resources | goldcopd.org | `read: goldcopd.org text/html 4318` | 4318 |  |
| `idsociety.org` | `idsociety.org` | front page | idsociety.org → www.idsociety.org | `read: www.idsociety.org text/html 5742` | 5742 |  |
| `idsociety.org` | `www.idsociety.org` | resources | www.idsociety.org | `read: www.idsociety.org text/html 3179` | 3179 | yes |
| `iwgdfguidelines.org` | `iwgdfguidelines.org` | checks | iwgdfguidelines.org | `read: iwgdfguidelines.org text/html 3327` | 3327 | yes |
| `kdigo.org` | `kdigo.org` | resources | kdigo.org | `read: kdigo.org text/html 3129` | 3129 | yes |
| `thalassaemia.org.cy` | `thalassaemia.org.cy` | bank | thalassaemia.org.cy | `read: thalassaemia.org.cy text/html 2910` | 2910 | yes |
| `thoracic.org` | `thoracic.org` | checks | thoracic.org → www.thoracic.org | `read: www.thoracic.org text/html 7926` | 7926 | yes |
| `thoracic.org` | `www.thoracic.org` | front page | www.thoracic.org | `refused: site.thoracic.org` |  |  |
| `uroweb.org` | `uroweb.org` | bank | uroweb.org | `read: uroweb.org text/html 8548` | 8548 | yes |
| `academic.oup.com` | `academic.oup.com` | checks | academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `academic.oup.com` | `academic.oup.com` | bank | academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `academic.oup.com` | `academic.oup.com` | front page | academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `acpjournals.org` | `acpjournals.org` | front page | acpjournals.org | `not reached: acpjournals.org status 403` |  |  |
| `acpjournals.org` | `www.acpjournals.org` | resources | www.acpjournals.org | `not reached: www.acpjournals.org status 403` |  |  |
| `acpjournals.org` | `www.acpjournals.org` | resources | www.acpjournals.org | `not reached: www.acpjournals.org status 403` |  |  |
| `acpjournals.org` | `www.acpjournals.org` | front page | www.acpjournals.org | `not reached: www.acpjournals.org status 403` |  |  |
| `ahajournals.org` | `ahajournals.org` | front page | ahajournals.org | `not reached: ahajournals.org status 403` |  |  |
| `annalsofoncology.org` | `annalsofoncology.org` | front page | annalsofoncology.org | `not reached: annalsofoncology.org status 403` |  |  |
| `ashpublications.org` | `ashpublications.org` | front page | ashpublications.org | `not reached: ashpublications.org status 403` |  |  |
| `ascopubs.org` | `ascopubs.org` | front page | ascopubs.org | `not reached: ascopubs.org status 403` |  |  |
| `atsjournals.org` | `atsjournals.org` | front page | atsjournals.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `.biomedcentral.com` | `bmcmedicine.biomedcentral.com` | front page | bmcmedicine.biomedcentral.com → link.springer.com | `refused: idp.springer.com` |  |  |
| `bmj.com` | `bmj.com` | front page | bmj.com → www.bmj.com | `not reached: www.bmj.com status 403` |  |  |
| `bmj.com` | `www.bmj.com` | front page | www.bmj.com | `not reached: www.bmj.com status 403` |  |  |
| `ard.bmj.com` | `ard.bmj.com` | front page | ard.bmj.com | `not reached: ard.bmj.com status 403` |  |  |
| `gut.bmj.com` | `gut.bmj.com` | front page | gut.bmj.com | `not reached: gut.bmj.com status 403` |  |  |
| `jnnp.bmj.com` | `jnnp.bmj.com` | front page | jnnp.bmj.com | `not reached: jnnp.bmj.com status 403` |  |  |
| `thorax.bmj.com` | `thorax.bmj.com` | front page | thorax.bmj.com | `not reached: thorax.bmj.com status 403` |  |  |
| `diabetesjournals.org` | `diabetesjournals.org` | front page | diabetesjournals.org | `not reached: diabetesjournals.org status 403` |  |  |
| `jamanetwork.com` | `jamanetwork.com` | resources | jamanetwork.com | `not reached: jamanetwork.com status 403` |  |  |
| `jamanetwork.com` | `jamanetwork.com` | front page | jamanetwork.com | `not reached: jamanetwork.com status 403` |  |  |
| `jama.jamanetwork.com` | `jama.jamanetwork.com` | front page | jama.jamanetwork.com → jamanetwork.com | `not reached: jamanetwork.com status 403` |  |  |
| `journal-of-hepatology.eu` | `journal-of-hepatology.eu` | front page | journal-of-hepatology.eu | `not reached: journal-of-hepatology.eu status 403` |  |  |
| `journals.lww.com` | `journals.lww.com` | front page | journals.lww.com | `refused: www.ovid.com` |  |  |
| `journals.sagepub.com` | `journals.sagepub.com` | front page | journals.sagepub.com | `not reached: journals.sagepub.com status 403` |  |  |
| `karger.com` | `karger.com` | front page | karger.com | `not reached: karger.com status 403` |  |  |
| `kidney-international.org` | `kidney-international.org` | front page | kidney-international.org | `not reached: kidney-international.org status 403` |  |  |
| `liebertpub.com` | `liebertpub.com` | front page | liebertpub.com → www.liebertpub.com → journals.sagepub.com | `not reached: journals.sagepub.com status 403` |  |  |
| `liebertpub.com` | `www.liebertpub.com` | front page | www.liebertpub.com → journals.sagepub.com | `not reached: journals.sagepub.com status 403` |  |  |
| `link.springer.com` | `link.springer.com` | checks | link.springer.com | `refused: idp.springer.com` |  |  |
| `link.springer.com` | `link.springer.com` | front page | link.springer.com | `refused: idp.springer.com` |  |  |
| `linkinghub.elsevier.com` | `linkinghub.elsevier.com` | front page | linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com status 403` |  |  |
| `mja.com.au` | `mja.com.au` | front page | mja.com.au → www.mja.com.au | `read: www.mja.com.au text/html 9534` | 9534 |  |
| `mja.com.au` | `www.mja.com.au` | front page | www.mja.com.au | `read: www.mja.com.au text/html 9534` | 9534 |  |
| `nature.com` | `nature.com` | front page | nature.com → www.nature.com | `refused: idp.nature.com` |  |  |
| `nature.com` | `www.nature.com` | front page | www.nature.com | `refused: idp.nature.com` |  |  |
| `nejm.org` | `nejm.org` | front page | nejm.org → www.nejm.org | `not reached: www.nejm.org status 403` |  |  |
| `nejm.org` | `www.nejm.org` | resources | www.nejm.org | `not reached: www.nejm.org status 403` |  |  |
| `nejm.org` | `www.nejm.org` | resources | www.nejm.org | `not reached: www.nejm.org status 403` |  |  |
| `nejm.org` | `www.nejm.org` | front page | www.nejm.org | `not reached: www.nejm.org status 403` |  |  |
| `clinician.nejm.org` | `clinician.nejm.org` | front page | clinician.nejm.org | `read: clinician.nejm.org text/html 1994` | 1994 |  |
| `.onlinelibrary.wiley.com` | `aasldpubs.onlinelibrary.wiley.com` | front page | aasldpubs.onlinelibrary.wiley.com | `not reached: aasldpubs.onlinelibrary.wiley.com status 403` |  |  |
| `publications.ersnet.org` | `publications.ersnet.org` | checks | publications.ersnet.org | `not reached: publications.ersnet.org status 403` |  |  |
| `publications.ersnet.org` | `publications.ersnet.org` | front page | publications.ersnet.org | `not reached: publications.ersnet.org status 403` |  |  |
| `sciencedirect.com` | `sciencedirect.com` | front page | sciencedirect.com → www.sciencedirect.com | `not reached: www.sciencedirect.com status 403` |  |  |
| `sciencedirect.com` | `www.sciencedirect.com` | front page | www.sciencedirect.com | `not reached: www.sciencedirect.com status 403` |  |  |
| `thelancet.com` | `thelancet.com` | front page | thelancet.com | `not reached: thelancet.com status 403` |  |  |
| `thieme-connect.com` | `thieme-connect.com` | front page | thieme-connect.com → www.thieme-connect.com | `read: www.thieme-connect.com text/html 379` | 379 |  |
| `thieme-connect.com` | `www.thieme-connect.com` | front page | www.thieme-connect.com | `read: www.thieme-connect.com text/html 379` | 379 |  |
| `thieme-connect.de` | `thieme-connect.de` | front page | thieme-connect.de → www.thieme-connect.de | `read: www.thieme-connect.de text/html 379` | 379 |  |
| `thieme-connect.de` | `www.thieme-connect.de` | front page | www.thieme-connect.de | `read: www.thieme-connect.de text/html 379` | 379 |  |
| `dermnetnz.org` | `dermnetnz.org` | front page | dermnetnz.org | `read: dermnetnz.org text/html 3165` | 3165 |  |
| `msdmanuals.com` | `msdmanuals.com` | front page | msdmanuals.com → www.msdmanuals.com | `read: www.msdmanuals.com text/html 3435` | 3435 |  |
| `msdmanuals.com` | `www.msdmanuals.com` | front page | www.msdmanuals.com | `read: www.msdmanuals.com text/html 3435` | 3435 |  |

## The reader's forms and the DOIs

One DOI for each prefix and journal of the data. `doi.org` passes the reader on; the
last host requested is the publisher's.

| Asked | Address from | Hosts requested | Outcome | Characters | Marker |
|---|---|---|---|---|---|
| `pmid:` | reader's form | eutils.ncbi.nlm.nih.gov | `read: eutils.ncbi.nlm.nih.gov text/plain 1706 pmid 19845597` | 1706 |  |
| `pmc:` | reader's form | eutils.ncbi.nlm.nih.gov → www.ebi.ac.uk | `not reached: www.ebi.ac.uk status 500` |  |  |
| `doi search` | reader's form | www.ebi.ac.uk | `read: www.ebi.ac.uk application/json 13609` | 13609 | yes |
| `10.1001/jama.` | doi, bank | doi.org → jamanetwork.com | `not reached: jamanetwork.com status 403` |  |  |
| `10.1001/jamadermatol.` | doi, bank | doi.org → jamanetwork.com | `not reached: jamanetwork.com status 403` |  |  |
| `10.1002/hem` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1002/hep.` | doi, bank | doi.org → journals.lww.com | `not reached: journals.lww.com status 403` |  |  |
| `10.1002/jbmr.` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1002/ueg` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1007/s` | doi, bank | doi.org → link.springer.com | `refused: idp.springer.com` |  |  |
| `10.1016/s` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.annemergmed.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.annonc.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.ard.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.chest.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.clnu.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.cmi.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.eimce.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.ejvs.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.esmoop.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.jhep.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.jtha.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.kint.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.pan.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.resuscitation.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1016/j.semarthrit.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1038/s` | doi, bank | doi.org → www.nature.com | `refused: idp.nature.com` |  |  |
| `10.1055/a` | doi, bank | doi.org → www.thieme-connect.de | `read: www.thieme-connect.de text/html 379` | 379 | no |
| `10.1089/sur.` | doi, checks | doi.org → journals.sagepub.com | `not reached: journals.sagepub.com status 403` |  |  |
| `10.1089/thy.` | doi, bank | doi.org → journals.sagepub.com | `not reached: journals.sagepub.com status 403` |  |  |
| `10.1093/ageing` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1093/annonc` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1093/cid` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1093/ecco` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1093/ejendo` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1093/esj` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1093/eurheartj` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1093/hropen` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1097/ccm.` | doi, bank | doi.org → journals.lww.com | `not reached: journals.lww.com status 403` |  |  |
| `10.1097/eja.` | doi, bank | doi.org → journals.lww.com | `not reached: journals.lww.com status 403` |  |  |
| `10.1111/all.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/bjh.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/codi.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/ddg.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/ene.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/j.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/jdv.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/jsr.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1111/nmo.` | doi, bank | doi.org → onlinelibrary.wiley.com | `not allowed: onlinelibrary.wiley.com` |  |  |
| `10.1136/annrheumdis` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1136/ard` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1136/ard.` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1136/esmoopen` | doi, bank | doi.org → linkinghub.elsevier.com | `not reached: linkinghub.elsevier.com needs a browser` |  |  |
| `10.1136/gutjnl` | doi, bank | doi.org → gut.bmj.com | `not reached: gut.bmj.com status 403` |  |  |
| `10.1136/jnnp` | doi, bank | doi.org → jnnp.bmj.com | `not reached: jnnp.bmj.com status 403` |  |  |
| `10.1136/thorax` | doi, bank | doi.org → thorax.bmj.com | `not reached: thorax.bmj.com status 403` |  |  |
| `10.1136/thoraxjnl` | doi, bank | doi.org → thorax.bmj.com | `not reached: thorax.bmj.com status 403` |  |  |
| `10.1159/` | doi, bank | doi.org | `refused: journals.bioscientifica.com` |  |  |
| `10.1161/cir.` | doi, bank | doi.org → www.ahajournals.org | `not reached: www.ahajournals.org status 403` |  |  |
| `10.1161/hyp.` | doi, bank | doi.org → www.ahajournals.org | `not reached: www.ahajournals.org status 403` |  |  |
| `10.1161/str.` | doi, bank | doi.org → www.ahajournals.org | `not reached: www.ahajournals.org status 403` |  |  |
| `10.1164/rccm.` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1177/` | doi, bank | doi.org → aao-hnsfjournals.onlinelibrary.wiley.com | `not reached: aao-hnsfjournals.onlinelibrary.wiley.com status 403` |  |  |
| `10.1182/bloodadvances.` | doi, bank | doi.org → ashpublications.org | `not reached: ashpublications.org status 403` |  |  |
| `10.1183/` | doi, bank | doi.org → publications.ersnet.org | `not reached: publications.ersnet.org status 403` |  |  |
| `10.1186/s` | doi, bank | doi.org → wjes.biomedcentral.com → link.springer.com | `refused: idp.springer.com` |  |  |
| `10.1200/jco.` | doi, bank | doi.org → ascopubs.org | `not reached: ascopubs.org status 403` |  |  |
| `10.1210/clinem` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1210/jc.` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.14309/ajg.` | doi, bank | doi.org | `refused: www.ovid.com` |  |  |
| `10.1530/ec` | doi, bank | doi.org | `refused: journals.bioscientifica.com` |  |  |
| `10.1530/eje` | doi, bank | doi.org → academic.oup.com | `not reached: academic.oup.com status 403` |  |  |
| `10.1530/etj` | doi, bank | doi.org | `refused: journals.bioscientifica.com` |  |  |
| `10.2337/dc` | doi, bank | doi.org → diabetesjournals.org | `not reached: diabetesjournals.org status 403` |  |  |
| `10.2471/b` | doi, bank | doi.org | `refused: iris.who.int` |  |  |
| `10.28920/dhm` | doi, bank | doi.org | `refused: www.dhmjournal.com` |  |  |

## What a learner enters

The hosts that earned a place, as `--websites` writes them (44):

`pmc.ncbi.nlm.nih.gov`, `eutils.ncbi.nlm.nih.gov`, `dailymed.nlm.nih.gov`, `ebi.ac.uk`, `www.ebi.ac.uk`, `ema.europa.eu`, `www.ema.europa.eu`, `www.fda.gov`, `medicines.org.uk`, `www.medicines.org.uk`, `nice.org.uk`, `www.nice.org.uk`, `www.shotuk.org`, `who.int`, `www.who.int`, `aasld.org`, `www.aasld.org`, `b-s-h.org.uk`, `bsg.org.uk`, `www.bsg.org.uk`, `cpoc.org.uk`, `ecco-ibd.eu`, `entnet.org`, `www.entnet.org`, `www.escardio.org`, `escp.eu.com`, `www.escp.eu.com`, `esvs.org`, `gi.org`, `goldcopd.org`, `idsociety.org`, `www.idsociety.org`, `iwgdfguidelines.org`, `kdigo.org`, `thalassaemia.org.cy`, `thoracic.org`, `www.thoracic.org`, `uroweb.org`, `mja.com.au`, `www.mja.com.au`, `clinician.nejm.org`, `dermnetnz.org`, `msdmanuals.com`, `www.msdmanuals.com`

## Left out, with the reason

| Entry | Host | Why |
|---|---|---|
| `doi.org` | `doi.org` | `73 runs through it, none with content` |
| `pubmed.ncbi.nlm.nih.gov` | `pubmed.ncbi.nlm.nih.gov` | `not reached: pubmed.ncbi.nlm.nih.gov status 203; read: pubmed.ncbi.nlm.nih.gov text/html 3646` |
| `ncbi.nlm.nih.gov` | `ncbi.nlm.nih.gov` | `read: ncbi.nlm.nih.gov text/html 2213` |
| `ncbi.nlm.nih.gov` | `www.ncbi.nlm.nih.gov` | `not reached: pmc.ncbi.nlm.nih.gov browser check; not reached: www.ncbi.nlm.nih.gov browser check; read: www.ncbi.nlm.nih.gov text/html 2213` |
| `europepmc.org` | `europepmc.org` | `not reached: europepmc.org status 403` |
| `eur-lex.europa.eu` | `eur-lex.europa.eu` | `not reached: eur-lex.europa.eu status 202` |
| `fda.gov` | `fda.gov` | `not reached: www.fda.gov status 404` |
| `accessdata.fda.gov` | `accessdata.fda.gov` | `not reached: accessdata.fda.gov no answer` |
| `thinkkidneys.nhs.uk` | `thinkkidneys.nhs.uk` | `not allowed: thinkkidneys.nhs.uk` |
| `shotuk.org` | `shotuk.org` | `not allowed: shotuk.org` |
| `escardio.org` | `escardio.org` | `not reached: escardio.org no answer` |
| `esmo.org` | `esmo.org` | `not reached: www.esmo.org status 404; read: www.esmo.org text/html 591` |
| `esmo.org` | `www.esmo.org` | `not reached: www.esmo.org status 404; read: www.esmo.org text/html 591` |
| `academic.oup.com` | `academic.oup.com` | `not reached: academic.oup.com status 403` |
| `acpjournals.org` | `acpjournals.org` | `not reached: acpjournals.org status 403` |
| `acpjournals.org` | `www.acpjournals.org` | `not reached: www.acpjournals.org status 403` |
| `ahajournals.org` | `ahajournals.org` | `not reached: ahajournals.org status 403` |
| `ahajournals.org` | `www.ahajournals.org` | `not reached: www.ahajournals.org status 403` |
| `annalsofoncology.org` | `annalsofoncology.org` | `not reached: annalsofoncology.org status 403` |
| `ashpublications.org` | `ashpublications.org` | `not reached: ashpublications.org status 403` |
| `ascopubs.org` | `ascopubs.org` | `not reached: ascopubs.org status 403` |
| `atsjournals.org` | `atsjournals.org` | `not reached: academic.oup.com status 403` |
| `.biomedcentral.com` | `bmcmedicine.biomedcentral.com` | `refused: idp.springer.com` |
| `.biomedcentral.com` | `wjes.biomedcentral.com` | `refused: idp.springer.com` |
| `bmj.com` | `bmj.com` | `not reached: www.bmj.com status 403` |
| `bmj.com` | `www.bmj.com` | `not reached: www.bmj.com status 403` |
| `ard.bmj.com` | `ard.bmj.com` | `not reached: ard.bmj.com status 403` |
| `gut.bmj.com` | `gut.bmj.com` | `not reached: gut.bmj.com status 403` |
| `jnnp.bmj.com` | `jnnp.bmj.com` | `not reached: jnnp.bmj.com status 403` |
| `thorax.bmj.com` | `thorax.bmj.com` | `not reached: thorax.bmj.com status 403` |
| `diabetesjournals.org` | `diabetesjournals.org` | `not reached: diabetesjournals.org status 403` |
| `jamanetwork.com` | `jamanetwork.com` | `not reached: jamanetwork.com status 403` |
| `jama.jamanetwork.com` | `jama.jamanetwork.com` | `not reached: jamanetwork.com status 403` |
| `journal-of-hepatology.eu` | `journal-of-hepatology.eu` | `not reached: journal-of-hepatology.eu status 403` |
| `journals.lww.com` | `journals.lww.com` | `not reached: journals.lww.com status 403; refused: www.ovid.com` |
| `journals.sagepub.com` | `journals.sagepub.com` | `not reached: journals.sagepub.com status 403` |
| `karger.com` | `karger.com` | `not reached: karger.com status 403` |
| `kidney-international.org` | `kidney-international.org` | `not reached: kidney-international.org status 403` |
| `liebertpub.com` | `liebertpub.com` | `not reached: journals.sagepub.com status 403` |
| `liebertpub.com` | `www.liebertpub.com` | `not reached: journals.sagepub.com status 403` |
| `link.springer.com` | `link.springer.com` | `refused: idp.springer.com` |
| `linkinghub.elsevier.com` | `linkinghub.elsevier.com` | `not reached: linkinghub.elsevier.com needs a browser; not reached: linkinghub.elsevier.com status 403` |
| `nature.com` | `nature.com` | `refused: idp.nature.com` |
| `nature.com` | `www.nature.com` | `refused: idp.nature.com` |
| `nejm.org` | `nejm.org` | `not reached: www.nejm.org status 403` |
| `nejm.org` | `www.nejm.org` | `not reached: www.nejm.org status 403` |
| `.onlinelibrary.wiley.com` | `aasldpubs.onlinelibrary.wiley.com` | `not reached: aasldpubs.onlinelibrary.wiley.com status 403` |
| `.onlinelibrary.wiley.com` | `onlinelibrary.wiley.com` | `not allowed: onlinelibrary.wiley.com` |
| `.onlinelibrary.wiley.com` | `aao-hnsfjournals.onlinelibrary.wiley.com` | `not reached: aao-hnsfjournals.onlinelibrary.wiley.com status 403` |
| `publications.ersnet.org` | `publications.ersnet.org` | `not reached: publications.ersnet.org status 403` |
| `sciencedirect.com` | `sciencedirect.com` | `not reached: www.sciencedirect.com status 403` |
| `sciencedirect.com` | `www.sciencedirect.com` | `not reached: www.sciencedirect.com status 403` |
| `thelancet.com` | `thelancet.com` | `not reached: thelancet.com status 403` |
| `thieme-connect.com` | `thieme-connect.com` | `read: www.thieme-connect.com text/html 379` |
| `thieme-connect.com` | `www.thieme-connect.com` | `read: www.thieme-connect.com text/html 379` |
| `thieme-connect.de` | `thieme-connect.de` | `read: www.thieme-connect.de text/html 379` |
| `thieme-connect.de` | `www.thieme-connect.de` | `read: www.thieme-connect.de text/html 379` |

## Hosts the reader was sent to that the gate does not list

| Host | Sent there by |
|---|---|
| `site.thoracic.org` | `www.thoracic.org` |
| `idp.springer.com` | `link.springer.com` |
| `www.ovid.com` | `journals.lww.com`, `doi.org` |
| `idp.nature.com` | `www.nature.com` |
| `journals.bioscientifica.com` | `doi.org` |
| `iris.who.int` | `doi.org` |
| `www.dhmjournal.com` | `doi.org` |
