# Sources are read from the shell: `fetch_source.py`, under the fetch gate's list

Status: accepted (2026-12-16; issues #591 the spec, #592 this record). Supersedes one line of
ADR 0037 ("Fetching through the shell: refused"); the rest of ADR 0037 stands. The reader
was landed first; the briefs, the setup text and the tools followed (#599, #601, #603). Since #601
(the owner's option A, 2026-12-21) it is the helpers' one way to read a page: they have no
`WebFetch`, and each brief names the reader by its path (`turn.py`, `network_log`). Since #603
the examiner's own checks in the main chat read by it too: its tools cannot be taken away, so
`SKILL.md`'s tools table says it once, with the reason (a website prompt would stop the round),
and keeps `WebFetch` for a link the learner gives.

## What was measured (2026-12-16)

In a cloud session started from the Claude app, Claude Code 2.1.x, the owner's paid individual
plan (#591 holds the full tables). Three separate controls; only the first matters here.

| Control (as worded in the app that day) | Governs | Measured |
|---|---|---|
| Settings > Capabilities > "Use the internet while making files" > **Allowed websites** | The shell's network (an egress proxy outside the container) | Decides everything. A host not in it is refused (`connect_rejected, HTTP 403`); a host added there opens at once, in the running conversation, with no prompt. Account-wide, kept across conversations. |
| Settings > "Site permissions" ("Allow all sites") | Claude in Chrome and the built-in browser | No effect on the shell or on `WebFetch`. |
| The per-site prompt ("Allow once / Always for this site / Deny") | The `WebFetch` tool | Lasts one conversation. Silenced by neither setting above, nor by the fetch gate's `allow` (ADR 0037, "Measured in the app"). A session's home folder is new each time, so no saved rule lasts either. |

The third row is as it was that day. On 2026-12-19 `WebFetch` no longer asked in the chat, and
still asked in a scheduled task: "What was measured live for `WebFetch`" below.

- **An entry of "Allowed websites" matches exactly the host written**: `ebi.ac.uk` did not open
  `www.ebi.ac.uk`; `*.biomedcentral.com` opened hosts under it, not the bare name. Entries are
  added one at a time. On the Free plan only package managers can be allowed; on Team or
  Enterprise the admin sets it.
- **What read from the shell, through the reader**: `eutils.ncbi.nlm.nih.gov` (a PubMed
  abstract by PMID, DOI to PMID, PubMed Central full text), `www.ebi.ac.uk` (Europe PMC search
  and open full text), and the regulators' and societies' own sites (24 hosts named in #591).
- **What did not**: the pages of `pubmed.`, `pmc.` and `www.ncbi.nlm.nih.gov` (a browser check:
  status 203, or 131 characters of a check page), `academic.oup.com` (403),
  `link.springer.com` (a redirect to a login host), `eur-lex.europa.eu` (202, a wait page), two
  societies that redirect to a host not on the list, and `doi.org` where it lands on a
  publisher not allowed.
- **Not measured**: the journal hosts other than those two, any run under load, an
  unattended scheduled run, a session on the owner's Mac (#593, #595, #605). PDFs were
  measured for #594 (below, "A PDF").
- **Measured for #592, same day, same kind of session** (one run each; the pull request holds
  the lines): an `eutils` abstract, a Europe PMC search by `DOI:"…"` and a NICE
  recommendations page printed `read:`; a Wikipedia address `refused:` with no request made;
  `www.nejm.org` `not allowed:` after one try; `eur-lex.europa.eu` `not reached: … status 202`;
  the PubMed page `not reached: … status 203`. The PubMed Central article page answered with
  the article itself that time (80,153 characters), not with its browser check, so the check's
  detection is shown by tests only.

## What was measured for every listed host (2026-12-19, #593)

`python3 maintain.py fetch-survey` (`fetch_survey.py`, the maintainer's) asked every entry of
`hooks/fetch_hosts.txt` through the reader, from the same kind of session, after the owner had
added the journal hosts to his "Allowed websites": 186 addresses, each from the plugin's data
or the claims bank's sources, a host's front page, or built by the reader.
`docs/fetch-survey.md` holds the table (host names, outcome lines and counts only).

- **43 hosts answered with a page of content**: the two program interfaces
  (`eutils.ncbi.nlm.nih.gov`, `www.ebi.ac.uk`), `pmc.ncbi.nlm.nih.gov`, DailyMed, the
  regulators and public bodies, the societies, two edited references, and of the journal hosts
  only `mja.com.au` and `clinician.nejm.org` (front pages).
- **No DOI of the data reached a page**: 73 DOIs, one for each prefix and journal, were
  followed through `doi.org`; every landing was a publisher's 403, a page that needs a
  browser (`linkinghub.elsevier.com`), a sign-in host the gate does not list (Springer,
  Nature), or a host not on the list. So `doi.org` earns no place in a learner's list: a
  paper is read by the reader's forms (`pmid:`, `doi:`, `pmc:`), not by its landing page.
- **Left out, with their reason in the table**: every journal host but the two above; the
  pages of `pubmed.` and `www.ncbi.nlm.nih.gov` (status 203, a browser check; the front pages
  read, the records do not); `europepmc.org` (403; its interface on `www.ebi.ac.uk` reads);
  `eur-lex.europa.eu` (202); `esmo.org` (the site answers the reader 404 for the data's
  three addresses, pages a web search finds in place, and its front page gives 591
  characters); `accessdata.fda.gov` and `escardio.org` without `www.` (no answer: a
  certificate the shell does not accept); the Thieme hosts (379 characters, a front door).
- **The list a learner enters** is `hooks/allowed_websites.txt`: those 43 hosts, as
  `fetch-survey --websites` wrote them (`tests/test_allowed_websites.py` ties the file to the
  committed survey). With it the `websites` line of `open` and `start` is on; its words are
  #599's. `thinkkidneys.nhs.uk` left the gate's list the same day: it lands on another body's
  development host.
- **A rule made on the way**: a host earns its place when a request to it was part of a run
  that ended `read:` with at least the reader's `SHORT_TEXT` characters; where the data names
  addresses of an entry, those decide, and a front page speaks only for an entry the data
  does not name.

## Four UK sites asked for after a round (2026-12-24, #606)

One round's checkers had been refused four UK sites (S0052, #606); the owner entered them in his
"Allowed websites", and they were measured the same day, 10:31 to 10:33 UTC, in an agent's cloud
session. The reader was the plugin's, on a scratch copy whose `fetch_hosts.txt` also named the four.
**None joined either list; the survey and its 43 entries stand.**

| Host asked | Addresses asked | Outcome | Terms for a program |
|---|---|---|---|
| `www.shotuk.org` | front page, two content pages, one PDF | `read:` all four; 3,480, 2,015 and 1,908 characters, and 54,294 (27 pages) | `robots.txt` allows all, 10 s between requests; the terms do not name automated reading, restrict copying, and want permission for commercial use and wider circulation |
| `www.transfusionguidelines.org` | front page, `robots.txt`, a content page, one PDF | `refused: www.jpac.org.uk`, all four: the site sends every address on to a host the gate does not list | not read, for the same reason |
| `www.sps.nhs.uk` | front page, `robots.txt`, a content page, the terms page | `not allowed: sps.nhs.uk`, all four: the site sends every address on to the name without `www.`, which the account's network refused | not read, for the same reason |
| `bnf.nice.org.uk` | front page, `robots.txt`, two content pages | `not reached: bnf.nice.org.uk status 403`, all four: the network let the request through and the site refused it | the terms on `www.nice.org.uk` want the publishers' express permission for use with AI |

- **SHOT reads, and is not listed**: it fails the fourth condition of `fetch_hosts.txt`. No source
  of the public claims bank (6e160a1), no guideline check, no DOI landing and no helper's brief
  names it. Whether a round's refused host is reason enough is the owner's to decide.
- **JPAC and the Specialist Pharmacy Service** were not followed to the hosts they send the
  reader to: those two were not in what the owner had been asked to allow.
- **BNF stays out** on both counts, the site's refusal and its terms.

## What was measured live for `WebFetch` (2026-12-19, #600)

The owner present, in a cloud session started from the Claude app on his phone, the same
account, and two runs of a one-off scheduled task made from it. Made-up addresses on listed hosts and three front pages; no clinical content. Times
are UTC.

| Time | Who called `WebFetch` | Address | Outcome |
|---|---|---|---|
| 12:12 | the main chat | a listed host's front page, composed | `URL_NOT_ON_ALLOWLIST`, at once |
| 12:14:35–39 | `clinical-cme:cme-checker`, background | a made-up page on `kdigo.org`, written in its brief | `URL_NOT_ON_ALLOWLIST`, 4 s |
| 12:14:36–39 | a general-purpose helper, background | a made-up page on `goldcopd.org`, written in its brief | `URL_NOT_ON_ALLOWLIST`, 3 s |
| 12:14:40 | a third helper, no fetch | none | ran beside the two, 3 s |
| 12:16:18–25 | `clinical-cme:cme-checker`, background | a `kdigo.org` page that a web search of the main chat had listed | read, 7 s |
| 12:25:12–18 | `clinical-cme:cme-checker`, background | three pages (`www.nice.org.uk`, `www.who.int`, `www.idsociety.org`) the owner had typed, in one parallel batch | all three read, 6 s |
| 12:25:18–22 | the same helper | another page of `www.nice.org.uk`, composed | `URL_NOT_ON_ALLOWLIST`, 4 s |
| 12:37:40–12:38:53 | a one-off scheduled task: the main session and two helpers, five fetches | as in the next three rows | the run ended in 73 s; its report was not kept |
| 14:32:30–14:35:12 | the same task made again, its main session | a `www.who.int` page typed in the task's prompt | read, after 162 s: held until the owner agreed |
| 14:35:19–14:38:31 | its helper, `clinical-cme:cme-checker` | two pages and a made-up `goldcopd.org` page, typed in the task's prompt, one parallel batch | two read; the made-up page asked for and not found at its site; 192 s for the three: held until the owner agreed |
| 14:38:43–50 | its second helper | a `kdigo.org` page its own web search had listed | read, 7 s, nothing asked |

In the chat the owner saw no prompt. In the scheduled task's second run he did: "I had to
agree to a bunch", written into that run while it waited.

- **In the chat, the per-site prompt of 2026-12-16 was not met.** `WebFetch` read or refused
  within seconds; "Allow once / Always for this site / Deny" never showed. The refusal's own
  words: the chat opens only links that a search result or the user gave, or that a fetched
  page shows on its own site.
- **In the chat the rule is by address, not by site.** Read: an address the learner typed, an
  address a web search listed (a search of the main chat counted for a helper). Refused: any
  address composed, also on a site read a moment before, and also when written in the
  helper's brief.
- **A scheduled task still asks, and waits.** An address typed in the task's prompt counted
  as given, a made-up one too, and each was held until the owner agreed: 162 s for one fetch
  of the main session, 192 s for a helper's batch of three. Which calls were held is read
  from the waits, since no tool result shows a prompt. How long a fetch waits when nobody
  answers was not measured. The first run's 73 s show only that the same steps can pass
  quickly.
- **An address a web search listed was read at once in both**, 7 s each time, nothing asked.
- **The six measures of #600.** (1) Stopping a waiting helper, (3) one prompt or three and
  "Always for this site", (4) an answer given late: not measured. In the chat no helper ever
  waited; in the scheduled task one did, and nothing there was set up to stop it. (2) The main chat kept working, ran another helper and delivered its reply. (5) An
  unattended run does wait, for an address its prompt names: nothing was skipped, the fetch
  was held until the owner agreed. (6) The plugin's own
  helper and a general-purpose one were treated alike, so the gate's `allow` changes nothing
  here; the gate still refuses an unlisted host before the tool is asked.
- **Not measured**: a session started from the desktop app or on the owner's Mac, another
  account or plan, a link followed from a fetched page, what the prompt in a scheduled task
  says and how many there were, and how long it holds a run that nobody answers. One session of one day: the product changed between 2026-12-16 and
  2026-12-19 and can change again.

**Decided (the owner, in that session): no-go for the leftovers helper as #602 describes it.**
It was designed round a prompt a learner in the chat might answer; in the chat there is no
prompt to offer, and in a scheduled task, where there is one, nobody is there to answer and
the run is held. Decision 4 of the spec (#591) reads accordingly: a source the reader cannot
read is "not verified". What the measurement opens instead is put to #601, not decided here:
an address a helper's own search listed was read at once and unasked in both kinds of
session, so a helper could keep `WebFetch` as a second route for such an address only, never
for one it composed or was handed.

## Decision

- **A helper reads a page with `python3 <skill>/scripts/fetch_source.py <address>`.** One
  address in; the first line out is the outcome (`read:`, `refused:`, `not allowed:`,
  `not reached:`, `no gate:`, `not written:`), then the page's text.
- **The plugin's list stays the guard.** The reader loads the gate itself
  (`hooks/fetch_gate.py`, by its path, compiled in memory so nothing is written beside it) and
  asks `judge` about the first address and about every redirect before requesting it. A host
  in the learner's "Allowed websites" but not on the plugin's list is refused, and never
  requested.
- **A learner's own list is not read.** A program run from a shell would take the data folder
  from its caller (security review of pull request #621), and since #573 (owner, 2026-12-21)
  neither the gate nor the reader has a list but the shipped one.
- **Redirects**: at most 5, each judged; one to plain http is asked as https (the gate reads
  https only); the opener follows none itself. A `Refresh` header and a page's meta refresh are
  not followed.
- **An honest request**: one GET for each address, no cookies, no credentials, a User-Agent
  that names the plugin, never a browser's. A dropped line is tried once more; a refusal by the
  account's proxy is final and not retried. At most 3 MiB are read, and the outcome line says
  when the page was longer.
- **One run ends within 60 seconds** (`DEADLINE`), in every phase: the work is done beside a
  clock (a second thread; the first waits 60 seconds and then answers
  `not reached: <host> too slow`), so an answer whose first lines drip, a slow body and a
  slow reading of the page are all bounded alike, with no wait added. Inside the work no
  request starts after the deadline and no wait on the line is longer than the time left.
  The second review of #621 had measured header lines dripped past 100 and 280 seconds. What
  the clock cannot end is a single step of compiled code that never yields; for that the
  program sets the system's alarm at 120 seconds, which ends it without a line (not on
  Windows). No such step is known.
- **A page does not choose its decoder.** A charset named by the header or the page is used
  only if it is in a fixed set (the UTF, ISO 8859, windows-125x, East Asian and KOI8 names);
  any other is passed over for UTF-8. The second review had measured `charset=punycode`:
  640 KB took 55.8 seconds.
- The text is made in one pass. The review of #621 had measured a
  quadratic clean-up: 200,000 non-breaking spaces took 83 seconds, 20,000 unclosed CDATA
  marks 14; a page as large as the cap now takes under two seconds, and tests bound it.
- **An honest `read:`**: only status 200, and only text (HTML and XML as their text, JSON and
  plain text as they came; a PDF as the text of its pages, see "A PDF" below; packed or
  binary bytes under any type are `not text`). An HTML page whose text is short
  (under 600 characters) and holds a known marker is `not reached: <host> browser check`,
  `… sign-in` or `… needs a browser`; a page with no text at all likewise. The markers are data
  in the script (`MARKERS`), each with a test; a long page is never judged by them.
- **The outcome line carries the host and fixed words only**: never a path, a query, a word of
  the page or of a fault; of the server's content type only the characters of a media type, 40
  at most. Every fault ends as one outcome line, never as a traceback.
- **`--out FILE` lands in the folder the caller names and nowhere else**: the folder must
  exist, the name must not be a link, a file with a second name (a hard link, by which a list
  of hosts could be rewritten) or anything but a plain file, and the gate's own guard
  (`guarded`) refuses the gate's files, the plugin's folder and its data folder; any path
  through `plugins/data` is refused too, since a shell need not carry the variable that names
  the data folder. The folder is opened at the check, by its real path, one name at a
  time from the root and through no link, and the path of the folder that was opened is
  judged again with the file's name; the file is then written into that open folder without
  waiting for a pipe (the third review had landed text in `hooks/` by flipping a link between
  the judging and the opening; its probe now lands 0 of 6,000): a folder, a link or a pipe put
  in its place while the page is fetched changes nothing (the second review had moved a link
  to `hooks/` there). This needs a file opened inside an open folder (`dir_fd`): Python 3.8
  on Linux and macOS has it; Windows does not, and there the path is used a second time. It is decided
  before anything is requested; the file is written without following a link, readable by the
  caller alone.
- **Without the gate there is no reader.** The skill folder installed without the plugin has no
  `hooks/`: the reader prints `no gate:` and requests nothing. A shipped list that cannot be
  read is the same, never an empty list.
- **A PDF is read as the text its pages show** (#594), by `scripts/pdf_text.py` beside the
  reader: standard library only, loaded by its path and only when a PDF came. A PDF is known
  by its first bytes (`%PDF-`), whatever type the server names; an HTML page at an address
  ending in `.pdf` is a page. The line is `read: <host> application/pdf <characters>
  (N pages[, not all read])`, and a form feed stands between two pages.
  - **The PDF itself is never written anywhere**: not to the work folder, not beside `--out`,
    not to the ledger. Only its text is printed, or written by `--out` under that option's own
    rule. (Issue #594 first proposed saving the file for the `Read` tool; with a reader in the
    program there is no file to guard, and no second tool in the chain.)
  - **Nothing in a PDF is run, opened or followed.** The reader looks only at the page tree,
    the fonts a page names and the forms a page places. Scripts, actions, links, attachments,
    form values and comments are never looked at (a test watches which objects are asked
    for); a stream the file says lies in another file is not read; no address is taken from a
    PDF; a locked one is `not reached: <host> pdf locked`, with no key tried.
  - **Bounded.** The bytes are the reader's own 3 MiB; the run's 60 seconds are asked for at
    every part and every 2,048 drawing steps. One part unpacks to at most 8 MiB, and all parts
    together, packed or not, are read to 32 MiB (each use counted again), so a small file that unpacks to very much is
    cut, not held; objects, nesting, values, pages, forms inside forms, the entries kept for
    fonts and the text each have a cap, named in the module's first lines. Every pattern is
    matched in one pass, and no long number is worked out. Only one packing is undone
    (`FlateDecode` without a predictor).
  - **Honest about what was not read.** `not all read` when a bound cut the work, a part was
    packed another way or did not unpack, the file's end was missing (a file longer than the
    cap: its pages then come in file order), or most shown codes had no character (fonts
    without a table to Unicode). A file whose pages show no text (a scan) is
    `not reached: <host> pdf without text`; no text and parts that did not unpack is
    `pdf not read`.
  - **Measured** (2026-12-16, a cloud session, each file read live through the reader; counts
    only, in the pull request of #594): eight PDFs of six listed hosts within the cap, 5 to 312
    pages, read whole in 0.1 to 3.2 seconds; against `pdftotext` on the same bytes, 99.7 to
    99.9 % of its words found and 99.5 to 99.9 % of the reader's words found there. Two files
    longer than the cap: one read in part and said so, one locked file whose lock lies past
    the cap `pdf not read`.
  - **Not done**: no page can be asked for by its number (a long file is cut at `--max-chars`
    like a page; `--out` with a larger cut holds it all); text is in the order the file draws
    it, so columns and tables come as drawn; no scan is read (no OCR).
- **A paper is named by its number** (#595): `pmid:<digits>`, `doi:<doi>`, `pmc:PMC<digits>`
  or `title:<words>`, and the reader builds the addresses on the two program interfaces
  already listed (`eutils.ncbi.nlm.nih.gov`, `www.ebi.ac.uk`): a helper cannot mistype them,
  and a brief needs one short line where it needed two long addresses. Each built address
  is judged, paced and read like any other, within the one deadline.
  - **Strict input**: a PMID is 1 to 9 digits, a PMCID `PMC` and 1 to 9 digits, a DOI the
    usual shape (`10.`, 4 to 9 digits, `/`, at most 200 of `-._;()/:`, letters and digits),
    percent-encoded into the query; a title is letters, digits and dashes only, cut to the
    gate's 512 characters after the host. Anything else is `refused: <form> form`, with no
    request.
  - **Fall-through**: a DOI is looked up in PubMed and taken only when PubMed names one PMID
    whose record names that DOI; otherwise Europe PMC's record. A PMCID is read from PubMed
    Central when its answer holds the article's body; otherwise from Europe PMC's open full
    text (`no open text` when it has none). The outcome line names what was found
    (`pmid N`, `pmcid PMCN`), and only in its strict form: a number of another shape never
    reaches the line.
  - **A Europe PMC record is a few lines**: title, journal, year, PMID, DOI, PMCID and the
    abstract, nothing else of it (one hit is about 17,000 characters of JSON). JSON is read
    without working out any number (`parse_int=str`): a page of digits cannot hold the
    program in one step the clock cannot end; a value nested too deep is no value.
  - **Polite under load**: requests of one run are kept 0.34 s apart at NCBI (three a second
    without a key, its published limit) and 0.12 s at Europe PMC (ten a second, its
    staff's stated limit); every NCBI address built names `tool=clinical-cme`, and no key is
    sent. A `429` or `503` from either is waited out (1, 2, 4, 8 s, each times 0.5 to 1.5 at
    random, or a `Retry-After` of whole seconds if longer) and asked again: at most 4 waits
    and 20 s of them in one run, never a wait that leaves less than 10 s of the deadline;
    then `not reached: <host> busy`. Nothing is shared between two runs (no file, no lock):
    helpers started together are spread by the random part of their waits. Any other host,
    and any other status, is asked once, as before.
  - **Measured** (2026-12-17, this container's shell, through the script): see the pull
    request of #595 for the outcome lines.
- **A helper reads the section it needs, and more when it needs more** (#927, part 3 of #920):
  `--find '<words>'` (up to six), `--section N` and `--keep FOLDER`, by `scripts/page_sections.py`
  beside the reader, loaded only when one of them is given. Without them the reader prints what it
  printed before; its text is made by the same code.
  - **What it must not do is show a figure without its limit**, nor a dose that is struck out as one in
    force. So a section is printed whole, never as the lines round the words, and **whatever belongs to
    what is printed and is left out is named by its number**. Two reviews of #950 found, on made-up
    pages, case after case where the first versions left something out in silence; each has a test.
  - **What cannot be told is said, whatever the case** (after the second review). No list of cases
    is ever whole, so three things are always at the end of what is printed: **every section not
    printed**, by its number; **every line not printed that reads like a limit on use** (never,
    maximum, contraindicated, kidney, pregnancy, only if, or anything under a heading that says so),
    quoted in short with its section and the heading above, those on the words looked for first, up
    to 2,000 characters, and past that how many more there are and in which sections; and **every
    raised sign or symbol whose note is not certain**: none found, several lines that begin with it
    (or one that may be of a list), or a number taken for a reference. Only 2 and 3 after a length, a
    second or the letter of a statistic, a negative figure, a figure after 10 with a count round it, a
    charge and an ordinal are no signs. Measured on made-up pages of 26,000 to 123,000 characters: it
    prints 1,400 to 2,100 characters more than before, 9 to 35 % of the page for one search and 53 %
    for two searches that each found a long section. A page about the kidney or pregnancy fills the room at once,
    and then most such lines are only counted and their sections named.
  - **What comes with a section**: the notes it points to elsewhere on the page, by a link or by a sign
    with which a line begins (`*`, `^a`, `^a,b`, `^(a)`, `^iii`, `^note 1`; of several lines with the sign
    all are given and said to be several), each to the end of its paragraph and the list after it, and
    those of the headings above it; the table or box it links
    to; the next section headed as notes; its subsections up to 12,000 characters; the lines under the
    headings above it; and of a short one (under 1,000 characters: one numbered recommendation) those
    beside it under the same heading, or, past 6,000, the one before and the one after. A section
    printed for one of these reasons brings its own notes and links. A list of references is named,
    not printed; a linked place in it that does not read as a reference is.
  - **A box in a section** (an aside, a figure, a `section` element) with a heading of its own ends
    where its element ends: the section goes on after it, under a number of its own. After a mere frame
    (a `div`), which may be a column as well, the section that may hold the rest is named, after
    several in a row too.
  - **The limit is said**: 24,000 characters for all of it (one answer of a helper's shell holds
    30,000). A section longer than 12,000 is in passages of about 4,000, cut between two lines and
    not inside a table (a table longer than 12,000 is, each part opening with its caption, its whole
    head, its group and the rows it refers to). Its first passage is always tried first, since what
    holds for all of a section is said there, and every other passage is named.
  - **`NOT FOUND` is a word on the search, not on the page**, and says so; it tells where each word
    stands alone, gives the headings, and says when only a part of the page could be read. Words are
    found in any case, by their beginning, with or without a dash or a line's end inside; a number
    only whole. It knows no synonyms: that is why a checker may call a place not found only after
    other words or the whole page.
  - **No headings**: a PDF's sections are its pages, each printed with the page before and after;
    any other page is cut into passages, printed the same way with the first of the page. What belongs
    together cannot be told there, so all the others are named. A page of at most 6,000 characters is
    printed whole.
  - **Kept pages.** `--keep` holds the page in a folder of the helper's work folder, under `--out`'s
    own rules, for 12 hours, in a file whose name tells nothing. The gate judges the address at each
    look as before, and the host the page came from in the end. A file that is not as it was written
    (its sum) is asked for again. **The author and the checker have a folder each**: the checker asks the website
    itself (ADR 0031), and its re-check of the same preparation reads its own copy.
  - **The outcome line** ends with `(printed N)`, and with `(kept)` when nothing was requested: the
    network log sets N against the page's characters, and counts a kept look as no fetch.
  - **Not known**: headings that a page shows only by bold type or a style, which stay lines of the
    section they stand in; **text struck out by a CSS class** (the style sheet is not read: only `del`,
    `s`, `strike` and a `line-through` in the element's own style are told), and a sign raised by a
    class or a style alone, which reads as a letter of the word before it, as in a PDF whose type does
    not tell; a note with neither a link nor a sign; which of several notes with one sign is meant; a
    limit in words that the list of English words lacks, or in another language; another section named
    in words alone ("see section 4.4"); what a drawing or a picture says.
    What it saves in a round is not measured yet: the record of #921 will show it.
- **A check names every site the account lacks** (#596): `python3 <skill>/scripts/check_sites.py
  [--json]` asks each entry's host for its front page, one `HEAD` (no body read, no redirect
  followed), judged by the gate first, eight hosts at once, each given 10 seconds for its whole
  request (an answer that drips is left behind in a daemon thread, so it neither holds a place
  nor the program's exit) and the whole check 30. Only an https proxy as urllib reads it counts
  as a proxy (`ALL_PROXY` does not). Any answer from the site, whatever its status, means the account allows the
  host; only the proxy's refusal of the tunnel is `missing`; no answer at all is reported
  apart. A sibling of the reader rather than a mode of it: it reads no page, so nothing of a
  page can reach its output, and the reader's arguments and inversions stay as they are. It
  reads `hooks/allowed_websites.txt` (the entries a learner adds, #593) and, until that file
  ships, `hooks/fetch_hosts.txt` with each entry checked as written; a tree is checked through
  the host named beside it (`# check: <host>`). Exit 0 when none is missing, 4 when any is.
  Measured live in an agent's cloud session only (#596's pull request); the owner's three runs
  wait for #593's list.
- **The ledger keeps the check's result** (#597): `cme.py websites --result <json>` stores the
  record `check_sites.py --json` printed in `config.websites` (host names and counts, and the
  entries of `hooks/allowed_websites.txt` it covered; never a page). The engine makes no
  request. `open` and `start` print `websites` only when there is something to do: `setup`
  (never checked, or a site missing at the last check) or `changed` (entries added to the
  plugin's list since the last check that found none missing). Nothing while the plugin ships
  no `allowed_websites.txt` (#593), and nothing once the learner declines
  (`config.websites_reminder` false). A round is never refused for it; the words are #599's.
- **The setup is offered after the first round** (#599, the owner's decision of 2026-12-24): the
  close of a learner's first round offers it once, in one line; a learner with rounds behind them
  gets it at their next close. The ledger's `websites_told` notes that close. Before it `open`,
  `start` and the close say nothing of websites; after it `open` and `start` print `websites` only
  for a learner who has begun (a site missing, or entries added). One who declined is not told of
  refused sites either (`fetch_not_allowed` at `start`, `network` at the close).
- **The network log** (#670): each fetch of a job, the examiner's and the helpers', is one line
  of `network.jsonl` in the work folder (a helper's brief names its file): who, the tool, the
  host and the outcome (`ok`, `not_allowed`, `approval`, `refused`, `failed`), or the reader's
  first line; never a path, a query or a word of a page. From that line a row also keeps (#921)
  how many characters of text the pages hold and how many the reader printed, blank for a page
  written to a file, which the line says (`(to a file)`). The steps that end a job's parts
  (`save`, `close`, `finish-prepare`, `finish-backfill`, `review`, `network --add`) take the
  lines into the ledger's `network` once each, so the log merges across devices by the rebase
  as the rest of the ledger does. **The site to add follows how an entry matches, as measured
  above**: exactly the host written, and `*.name` the hosts under `name` but not `name`; so a
  host is never cut to its registrable domain (`nih.gov` would not open
  `pmc.ncbi.nlm.nih.gov`): it is the plugin's `*.name` entry for a host under it, else the
  host itself. **Only a site on the plugin's own list is ever named** (`allowed_websites.txt`,
  else the gate's `fetch_hosts.txt`, read as `start` reads it for #598; none without a list):
  the reader reads no other host whatever the account allows, and a line a helper wrote after
  reading a page must not put that page's host before the learner. Taking the lines is best
  effort: a line too long, not JSON or too deep is skipped, and nothing in them stops a step.
  A site refused by the account (`not_allowed`) at least twice since it last answered, and
  not declined (`network --decline`), is suggested at the close
  (at most once a week, and only when one of them is new) and at a progress review, never
  during a round: one line and the sites, ready to paste one at a time. An `approval` is
  logged and counted, never suggested for (#680): by the table of the three controls it is
  `WebFetch`'s prompt, which that setting does not silence, and helpers fetched by `WebFetch`
  until #601.
- **Every condition is inverted** in `tests/fetch_gate_inversions.py` (the reader's 221, its
  papers' 121, the 131 of a page's sections, the PDF reader's 270 and the site check's 48, beside the gate's 89), and each
  inversion fails a test of `tests/test_fetch_source.py`, `tests/test_fetch_papers.py`,
  `tests/test_page_sections.py`, `tests/test_pdf_text.py` or `tests/test_check_sites.py`.

## Where it holds (#605)

For each kind of session: whether sources are read without a prompt, measured (with the date) or
not yet covered (and why). Started 2026-12-21, last changed 2026-12-24; the rows "not yet
measured" wait for the owner's runs (#605 points 1 and 3).

| Session | Reads without a prompt? | Evidence |
|---|---|---|
| Cloud chat started from the app on a computer | Yes, measured 2026-12-16 and 2026-12-19 | this record's sections above; #596's first run, `websites: 43 of 43 allowed` |
| Cloud chat started from the phone app | Yes, measured 2026-12-21 | `check_sites.py`: `websites: 43 of 43 allowed`, exit 0, at 15:00 UTC; the same account's "Allowed websites" apply |
| The reader started as a plain program, no hook of its plugin registered | Yes, measured 2026-12-24 | an agent's cloud session, the scripts run from a clone that is not an installed plugin: a PubMed abstract by `pmid:` printed `read:`; `check_sites.py`: `websites: 42 of 43 allowed; no answer: dailymed.nlm.nih.gov`, exit 0. The scripts read the gate's file themselves and ask no hook. A session with the setting `disableAllHooks` was not tried; what is lost there is the gate's guard on its own files (ADR 0037) |
| Skill copied alone, without the plugin's `hooks/` | Refuses plainly, fetches nothing; measured 2026-12-21, again 2026-12-24 | `fetch_source.py`: `no gate: the reader works only inside the clinical-cme plugin`, exit 6; `check_sites.py` the same, for the check |
| Overnight prep (scheduled, unattended, cloud) | Not yet measured | needs one real run by its schedule, then its report's `fetch_refused` and `fetch_not_allowed` (#605 point 1) |
| Claims weekly (scheduled) | Not applicable: reads no web page | its readers and checker read the private library's index text (`docs/tasks/claims-weekly.md`, `docs/passage-claims-pass.md`); network only for git |
| Claims weekly on a private bank (scheduled, once made) | Not applicable: reads no web page | `docs/tasks/claims-weekly-private.md`: the same text index, and git |
| Monthly watch (scheduled) | By its brief since 2026-12-24; not yet measured in a scheduled run | Part C uses web search only, and step 3a asks PubMed by a program of its own. Part A's tag checkers search, then read a page where a result does not settle a tag (`tag_check.md` step 2): with the shell reader of the task's clone, named in the brief of `docs/maintaining-guidelines.md`, Part A step 3 (#605 point 2; the owner, 2026-12-24), and no longer with `WebFetch`. What it does not read is `blocked:`, filed `uncertain` and `not_read`. Tried 2026-12-24 in an agent's cloud session from a clone made as the task makes it: a page of `www.nice.org.uk`, one of `gi.org` and a `pmid:` record printed `read:`; a host outside the list, `refused:`. The price: of the 65 web pages the records named as sources that day, 16 lie on hosts the list does not hold, so more tags may end `uncertain` |
| Library update (the owner's chat on the Mac) | Not applicable: reads no web page | `docs/tasks/README.md` |
| The owner's Mac (desktop app, terminal): no cloud proxy | Not yet measured | #605 point 3 |

## Why

The app's approval of a site for `WebFetch` lasts one conversation, and a plugin can make it
neither permanent nor unnecessary (ADR 0037, "Measured in the app"). Every round and every
preparation could stall on it. The shell's network is set once for the account and then never
asks. ADR 0037 refused this route because it "loses the host-level control"; the reader keeps
that control by applying the gate's own list and rules, at every hop, in the one program a
brief will name.

## What it is not

- **Not a wall.** The reader is the control by convention: a helper has the shell and could
  call a host directly. The briefs forbid it, and the account's "Allowed websites" bounds the
  damage to hosts already allowed there. That setting is account-wide: every shell of every
  conversation can reach those hosts, which is why the gate's four listing conditions decide
  what a learner is asked to enter.
- **Not a query filter.** A query string can carry 512 characters to a listed host, as with the
  gate. An address never holds learner data or a round's sealed content.
- **Not a way round a refusal.** The proxy's refusal is final: no relay, reader service, cache
  or tunnel; and a host the gate refuses for `WebFetch` is refused here by the same list.
- **Not a browser.** A site that answers programs with a check is not read; the reader says so
  instead of printing the check.
- **A page is data.** Nothing a page says is an instruction, and a page cannot add a host: the
  gate's guard on its own files stays, and `--out` cannot write them.

## Considered

- **The gate alone** (ADR 0037). It decides as designed, but the app asks the learner all the
  same; an `allow` from a hook does not reach that approval.
- **A connector** (the fetch carried out by a tool outside the plugin). Not a thing a plugin
  can ship for a colleague on a Pro plan to set up in a couple of minutes, and it moves the
  list of hosts out of the plugin's hands.
- **A saved rule** ("Always for this site", or allow rules in settings). The approval lasts one
  conversation, and a cloud session's home folder is new each time, so no saved rule lasts.
- **A warm-up message of typed links**, so that the learner approves every site at the start
  of a conversation. Still one round of prompts in every conversation, and none in an
  unattended preparation, where nobody answers.
- **A browser's User-Agent to pass a site's check.** Refused: the request says what it is.
