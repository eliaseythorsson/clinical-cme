# A private claims bank for each user

Replaces ADR 0032 (one public bank that every learner's rounds add to), and parts of ADR 0033 as said below. Decided by the owner on 2026-12-24 (#821); this record is written with the first step, #837.

A shared bank needed an inbox, submissions, invitations, agreement between accounts and a nightly job, and its claims were public although the terms of some of their sources do not settle that. One learner used it.

## Decision

- **Each user has a bank of their own, and it is private.** Nothing is contributed to anyone else's.
- **One setting names it**, `config.claims_bank`: `"page"`, the user's own store, or `"owner/name"`, a private GitHub repository. Null reads as the page. (From #837 to #839 null left a ledger with the shared bank and its inbox, so that moving an existing user was that one setting; both are gone since, and a ledger drops the inbox's setting at its next save.)
- **One layout.** Both places hold the same files under the same paths (`claims/`, `readings/`, `candidates/`). In the work folder they lie as they always have, so what reads claims does not know the place. `bank_place.py` reads the setting, `bank_merge.py` merges, `bank_own.py` and `scripts/bank_repo.py` know the places.
- **A round never edits the bank: it leaves a document.** The save and the close put what the round adds (claims, readings, live findings, claims in doubt) into the user's store in the same publish as the ledger, and the ledger lists it until it has been merged. So nothing is written before the round is played, a failed write is made again at the next preparation, and a document merged twice adds nothing.
- **A repository is written by the session**, after the publish: a sparse fetch of the few files, the merge, one commit, a push to the default branch. If somebody pushed first, it fetches and merges again.
- **A page is written by the next preparation**, which has the files at hand, in one publish pinned to the page's version. If another device saved first, the merged files are dropped and the document stays listed.
- **A page's files have opaque names** (64 parts by a hash of the sub-topic): a tool call shows the names of the files it reads, and a sub-topic's would tell the learner what the next round is on.
- **Never a public repository.** It is asked of GitHub when the setting is made and before anything is sent, and only the answer "private" is a yes. A place that answers "public" is not read either. The stored setting is checked before it goes into a command.
- **A bank that is empty or out of reach stops nothing.** The round is written from the sources, and one line says so.

## Who gets one, and when (2026-12-24, #842)

- **A new learner, at setup.** `init` turns claims first on and names their page. It is not a question: they could not answer it. Setup says what the bank is, that two helpers and no physician check a dose, and that signing is the learner's own (the amendment on signing from the start).
- **One set up before, at their next round, told once in its closing message.** A ledger already written claims first is moved at the save, before what the round adds is filed; every other at the end of the close, so that the round in hand ends as it began. The move changes the two settings of the bank, and turns signing on (below). `bank_started` in the ledger says that it is settled, so an older engine carries it and nobody is moved twice.
- **One who used the shared bank is moved like the others** (#839). Reading the ledger takes its inbox away, and the closing message says one thing more: the shared bank has ended. Their cards that wait for a claim of the shared bank cannot come, since their own bank does not hold it: they are kept in the record, are no longer counted or listed for signing, and the close says so once (`not_held`). A later round's card on the same fact takes the place of one. One with an inbox who is not moved hears of the end of the shared bank too. A separate signing page stays as it is.
- **Nobody is moved who has a bank already**, who turned claims first off, or whose rounds are not prepared ahead, since only those read the bank and add to it.

This turns claims first on for every learner, also with Economy. What a claims-first preparation costs with Economy has not been measured.

## What a page holds (measured 2026-12-24, #838)

With made-up claims (about 820 bytes each with their readings; a real claim of the public bank averages 540), on one private page of the owner's account, from a cloud session. One run each, so the times are orders of size, not a benchmark.

| Made-up claims | Bank | Largest part | One round's eight parts, read | Written |
|---|---|---|---|---|
| 5,000 | 4.1 MB | 0.13 MB | 0.54 MB in one call, seconds | the whole bank, 4 MB: about 10 s |
| 20,000 | 16 MB | 0.51 MB | not read | eight parts, 2.1 MB: about 3 s |
| 50,000 | 41 MB | 1.3 MB | 5.1 MB: refused in one call; five parts, 3.5 MB: 2 s | the whole bank, 41 MB: about 8 s |

- **What fails first is the read**: one call gives at most 4 MiB and 32 files. A round's parts pass that at about 33,000 claims of this size. The engine then asks for them in several calls, so a round still works.
- **Storage did not fail**: the page held 76 MB, the most that was tried. One publish takes at most 64 MB and 256 files; a bank is at most 64 files and a round writes a few.
- **A publish made on an older version is refused** (seen live), which is what keeps two devices from losing each other's claims. A file the page lacks is named, and the others still come.

So the learner is told once, at 20 MB (about 25,000 such claims), that the bank is large for a page, and may move it.

## Moving a bank from the page to GitHub

The user makes an empty private repository and gives Claude access to it. The program copies, fetches the repository again and compares every file, and only then changes the setting, in one publish pinned to the page's version. A repository that holds claims the page's bank lacks is refused, also after an earlier copy. The page's copy stays until the user says that it may go, and goes only once the repository has been read again and holds as many claims, part for part (less those the user set aside there). There is no program for the way back; the export (`bank --export`) is a zip of the same files.

## What of ADR 0033 still holds

Kept: a later session's reading corroborates; the draw by which a round reads claims again, and the three more that are due; contested at once when an unsigned claim is read differently; a signature is not final; editing a signed claim; comments; every amendment on figures.

Gone, for a bank of one's own: the inbox and its guards (300 claims a day, 1 MB), invitations, the nightly merge, and sending as something that cannot be turned off. "Every learner" in its rules now means the user's own later rounds.

Not decided here: whether a dose or threshold needs a signature (#840); the signing page (#841) came with the amendment below. Until #840 the rule of ADR 0033 stands.

## A claim's standings, for one user

Nothing depends on another account.

- **Checked**: written in one of the user's rounds and checked against its source by a second helper.
- **Corroborated**: a later round of the same user read the source afresh and agrees. Each session is a new reader, so the same account may do it.
- **Signed**: the user has read it against its source. No other physician is needed.
- **Contested**: a later round read it differently, or the user won a dispute that rests on it, or both views held (#839), with the claim itself at fault (#942, below). No round uses it before reading it again; one that agrees may use it in that round, and it stays contested until the user settles it. A signature given on or before the day of the dispute goes with it, as an open dispute has always taken it in the bank's files: a dose the user showed to be wrong must not be keyed or carded on their earlier word. They sign it again, or withdraw it; a signature of a later day settles the dispute. The same holds for a claim demoted from signed. The dispute is listed, and a claim that enters after the dispute on it (its own document came later) enters contested. So it is with a claim that the disputed round wrote itself: the dispute is filed under the id the bank gave the claim, not the author's (#905).
- **In a later conversation** (#905) none of the round's files is at hand, so the save keeps in the session document which claims its items and cards rest on (`claims_held`: ids and points alone, and only of the parts in the record). A late reflection files its disputes from that, and nothing else; the close says when one reaches no bank.
- **No new claim under an old id** (#905). A later author who writes a claim anew, word for word and from the same page, has written the claim the bank holds: it has the same id. A preparation keeps the ids of all it read that are contested, disputed or withdrawn, offered to the author or not. Under such an id a contested dose, threshold or figure carries no key and no card, a disputed claim neither, and a withdrawn one is not used at all. In other words, or from another page, it is another claim, which this does not see.
- **The cards of the same close** (#905): those of the round that rest on a claim just put in doubt are left out of the Anki file, and in the deck they are set aside (`claim_doubt`) together with every earlier card on such a figure. They come back as the claim is settled, as after a preparation that finds it contested.
- **A dispute won before #905** on a round's own claim is found by the next preparation that reads the claim, where the ledger can tell (a page with signing: the round's dispute, and the claim among those taken off the list in use), counts at once and is filed then.
- **Withdrawn** by the user, or **lapsed** with its source's new edition.

A second source for the same fact is another claim, with standings of its own; ADR 0033 says when one is needed for a claim from a review.

## Considered

- *The whole bank as one file on the page*: every round would fetch all of it.
- *Merging into the page at the save*: the save would have to read the bank's files while the learner waits.
- *Submissions as branches or files in the repository, merged by a job*: a second inbox, and a claim would not be there for the next round.
- *A pull request for each round*: a private repository's checks draw on a monthly allowance (#835).

## Consequences

- A push goes to the default branch with the engine's own check of the files it touches, not the bank's full check. A rule on the repository that demands pull requests would stop it.
- A new claim is no longer given the bank's title for its document at the merge, as the nightly job did: that would need the whole bank. The weekly job can do it.
- Live findings wait in `candidates/`. On a page nothing reads them yet.

## Amendment (2026-12-24, #841 with #775: a signing page for everyone)

This replaces ADR 0033's rule that only the owner sees a signing page. The owner's page, its address, its rules and its signatures stay as they are, and the weekly job still merges them.

- **It is a view of the learner's Clinical CME page**, not another artifact: `claims_signing` is `"page"`, in force only with a claims bank of one's own. The view and the card's back write to one collection of the page's database, behind the same rules (owner only) and the same set-up, so all of ADR 0033's guards for card signatures hold.
- **Order**: claims that cards wait for, signatures the bank did not take (shown in the claim's present words), claims behind the learner's cards, then those that decided an answer, then the rest. The first come from a file of their own, `cards/to_sign.json`, written at a save or close when the list changes, because such a card is not in the deck yet. A card whose own text says another figure than its claims waits signed or not (#840), so the file does not name it, and the close asks nobody to sign for it: it says that the card's wording does not match the claim, and the next preparation that finds the claim sound in the bank gives the card back to the author, once, to be worded anew from it (`cards_rewrite`, reason `wording`; 2026-12-24). The third from the cards themselves; the last two from the page bank's parts, one at a time and only when asked for, so the size of the bank does not matter. A bank in a repository gives the first three only: the page cannot read a private repository.
- **One way of writing**: the view and the cards' script take turns, so an Undo waits until the cards have been changed and nothing writes back an entry that is gone. An entry said not to be saved is taken out if it lands later. One tried again after a preparation has read the page gets a new time, or it would never be carried.
- **Blinding, for the owner to decide**: a prepared round's own new claims enter the bank only when it is saved. Claims already in the bank that a prepared, unplayed round rests on can be seen in the view before that round is played, under "Everything else" or behind an older card. Nothing marks them, and nothing hides them. Built this way because hiding them would itself tell which claims the round uses; the alternative is to leave them out without a word until the round is played.
- **Reject** (`withdraw`) is offered in the view and on a card. Settling a claim in doubt is offered in the view only. An entry lifts a doubt only when it says that the claim was shown as in doubt, and never one from a reading that disagrees dated after the entry's day, nor a dispute of that day or later: the engine brings the bank's list of disputes for this.
- **The engine carries the entries**: a preparation reads them, uses them at once, and leaves them as one more document of `claims_out` (`signatures`), merged as a round's is. The key is in a document, and in its checksum, only when there is any. A document an older engine reads is refused and waits.
- **A count and a checksum (#775)**: each entry carries a sum over what it says, and `deck/signatures` the count and one sum over them. A list that does not match signs nothing, but its objections still hold claims back; the round goes on. An entry from before the sums counts as it did. It guards against a slip, not against deceit. The owner's separate signing page writes no sum yet.
- **Reminders**: the close speaks of what waits for a signature at most once in `signing_reminder_days` days (7; 0: never), for the owner too.

## Amendment (2026-12-24, #775 and #841: the Signing view does all that the owner's older page does)

Approved by the owner on 2026-12-24. The older page stays as it is until he says that he is content with the view.

- **A page cannot read a private repository, so the weekly task puts the bank beside the page.** After the
  signatures lie on the bank's `main`, `signing_list.py` writes the whole bank out in small files under
  `data/signing/`, and the task publishes them to the owner's page, only while nobody else can open it. No queue of
  400: with 49,726 claims the list is 249 files and 31 MB, and the view reads about 0.6 MB to open and one to five
  files for ten more claims or a search. The preparation does not make it: that would publish 30 MB each night for
  what the page works out itself (its own entries lie over the list until the bank holds them).
- **The list says how fresh it is** (`generated`), and through when the page's signatures are in it (`merged`). For
  an entry up to that time the bank's word stands, also when the claim has come into doubt since; for a later one,
  the entry's. A file of another list than the one opened is refused, so a list made anew is never mixed with it.
  A bank whose commit has not changed is not published again.
- **It may grow.** The number of files stays the same (at most 249) and their size grows. Each list lies in a folder of its own
  name, and `list.json` says which is in force: a list too large for one publish (64 MB) goes up in several, and the
  one before stays whole until the last of them.
- **A page that is shared.** Whoever can open the page can read all of it. The task takes the list off a page that others
  can open, and says so first in its report; the owner is told, in the steps and on the view, to have it taken off before he shares.
  That is true of the new version only: a file stays in the versions made before.
- **Order**: in use and unsigned; in doubt, with every reading; claims that cards wait for; what the bank did not
  take; edits suggested from his comments; the others behind cards and answers; the rest that needs a signature, what
  rounds wrote or read first; what needs none. Signed claims are found by search or filter. What is in use is the engine's word
  alone, and the bank's standing goes before a card's: a claim the list has in doubt is never shown as agreed.
- **A signature is of words.** An entry made in the view holds `seen.digest`, the engine's `claim_exact` of the
  kind, statement, source, place and addresses that were on the screen. In the engine and in the bank's merge one that does not match
  never counts, and the claim is shown again. One that matches may reject a claim, also
  beside the older page. It settles a doubt only when every reading that disagrees and every dispute the bank holds was on the
  screen: `seen.doubt` is their digest (`claim_doubt`), and no day is compared. An entry that does not say so settles none. The refused
  claim comes back with all that puts it in doubt. An objection on older words still holds the claim back. An entry on a card has no digest and
  is held to statement, place and address as before.
- **The older page's entries have none.** A sign or an edit there is held to the list it was made on: its queue keeps the times of
  the lists before it (`earlier`), so that a list published before the merge hides nothing, and a list counts as seen an
  hour after its time. When the claim was changed since that list, the entry is older than every list known, or the claim was withdrawn or lapsed
  before the run, it does not count and he is asked again. An earlier edit of his own, on either page, is no such change: his later word
  stands. The bank's merge and his own rounds judge alike.
- **Decision points proposed to the owner (#808) come with the list**, and his answer lies in the page's database
  (`proposals/<id>`). The weekly run marks an answer as read, which ends its Undo, and `signing_list.py --answers` gives
  it to the bank's own tool, which decides. The pull request on the blueprint is opened in a chat of his: a scheduled
  run never pushes to a public repository.
- **A signed claim is corrected by the physician alone**: found in the view, then "Edit and sign".
- **Who carries it**: while `claims_signing` names the older page, the weekly merge carries the entries of both
  pages, and his rounds read both at once. With `"page"` the engine carries them after each preparation.
- **Comments are private.** They lie in the page's own database (`private/<claim>`), beside a source text he has
  checked; the weekly review turns them into suggested edits (`suggestions/<id>`), and only his tap signs one. The older page's
  public comment is left out, since nobody else reads a private bank; those the bank holds are shown. "Copy
  signed.json" is left out too: the assistant reads the page itself.

## Amendment (2026-12-24, #842: signing for everyone from the start)

Decided by the owner on 2026-12-24. It replaces "signing is optional, and off until the learner asks" of #841 and #842, and the order of the amendment above. He wants each colleague to take responsibility for their own signing. A dose that two independent readings agree on may be used, and stands at the top of the colleague's Signing view.

- **Everyone with a page has the Signing view**, with the bank: at setup, or with the move to a bank of their own. It is told, not asked. The owner, and whoever else is not moved, are as before. A learner can turn it off in words ("turn signing off"), and it is not turned on for them again.
- **On is not set up.** Only a session can write the page's rules, so `config.claims_signing` says what the learner has and the time in `deck/signing` says whether the page is ready. Setup does the steps before the ledger exists, with every guard of ADR 0033: owner-only rules, an empty `signatures`, no entry ever written by Claude. A refused step stops nothing: one line says that signing is not on yet, and each close asks for it again until it is done, unless entries of an earlier set-up are in the way: then only the learner's word goes on. Before they are deleted he is told that what his bank has taken stays signed, and offered a copy (#905).
- **In use at once, unsigned.** Nothing changes in what releases a dose or threshold (#840), and a card still says that no physician has signed its fact. Nothing in a round waits for a signature unless the learner asked for only signed doses.
- **Order**: doses, thresholds and figures of another kind that need a signature, in use and unsigned; claims that cards wait for; signatures the bank did not take; the other claims behind cards; those that decided an answer; the rest. In use means that two readings agree on it, nobody has signed it, and it stands behind a card in the deck or a key that was allowed to rest on it decided an answer. The engine alone says so (`cards.claims_in_use`), keeps those claims in full in the ledger, and publishes them in `cards/to_sign.json`; the close counts the same list, so the reminder and the view agree, also before the deck has taken a new card in and wherever the bank lies. One read once is never on it. A claim leaves it with the very save or close that writes a won dispute or a reading that disagrees for the bank, whatever sub-topics are read later; so does one found signed, in doubt or reworded when a preparation reads or merges the bank, as does one whose card is set aside; the page itself drops what was put in doubt since.
- **One reminder** for all of it, at most once in seven days, and it can be turned off.
- **A page whose own time (`deck/signing`) is not the ledger's**, as after a refused publish, is found by the next preparation, and the close after it asks for the set-up again.
- **No bank without rounds prepared ahead**, at setup either: nothing would be added to it. It comes, and is told of, once they are.
- **A folder has no page**, so no Signing view. It is said in one line, and nothing stands in for it.
- **Cards on an older deck page**: signing is turned on once they have been moved to the main page, since the view reads the main page's own database.

## Amendment (2026-12-31, #942 of #936: a dispute about the demand makes a link)

Until now every dispute that the user won put the claim it named in doubt. Often the claim was accurate: a source lists a test in a work-up, and the round had taken marks for its absence in a patient who did not need it. The bank then doubted a true claim, and the next round could make the same demand from another.

- **A settled dispute says what was at fault**: the claim, the demand made on it, or neither (`fault`; `disputes.md` says how to tell). The close stops for a won dispute without it, before anything is recorded: a guess would teach the bank the wrong thing. The claim at fault: contested, as before. The demand: the claim keeps its standing, and a link is made. Neither, or an upheld mark: nothing. A dispute from before this says nothing, and counts as one on the claim, as it was filed.
- **A link** is a line of the bank's `links/links.jsonl`, apart from the claims: the claim that limits; the claim it limits, or, where the demand rested on none, the action alone, by its labels of the subject list and whether it was to be stopped; the sub-topic of the item; the day; how it was made (`dispute`, or `check` for a checker's ruling, #940); and digests of what the two claims said. No free text, so no debate and nothing of the learner can enter; nor the round's name. The author of a round has no way to make one: a claim's fields do not include it, and the engine writes a link from the dispute alone, never from what the examiner types but for the ids and the action's words.
- **It counts** while both claims are in the bank, neither withdrawn nor lapsed, and both say what they said. An edit ends it, since nobody has compared the new words; a contested claim still limits, and is to be read again as ever. A link to a page read for the dispute is made at once under the id that the finding has as a claim, and counts from the day that claim is filed.
- **What follows from it**: what limits a claim comes with it and first; the number and the length of a list are as they were. An author's list, which is long, has a claim with all that limits it or not at all. A search gives few, so there a claim that was found is never left out for its links: they take at most half of the places while claims wait, and how many more limit it is said. What limits an action is offered to every item on that sub-topic, five at most, and leads a search for the action within its topic. A link never says that the action is wrong: the author reads both.
- **The cards** of that round on the claim are held back, since they may teach the demand. The claim is sound, so neither a signature nor another reading lets them go: one written anew does. An older install would let one go; the next read of the ledger by this version holds it back again.
- **Taken back** by the owner: `bank --links`, `bank --unlink <id>`. The line stays, marked `undone` with its day, so that the same link, made again or still on its way, does not return. A dispute corrected later, its close run again, takes back by itself what the bank has of its links: the ledger keeps those of the last 30 rounds (`claims_links`).
- The Signing view is as it was.

**No moment loses data.** The last change of this kind (#906) let an older install drop what it did not know and mark the document done. So:

- Links leave a round in **a document of their own**, under a field that is part of its checksum. An engine from before links cannot confirm the sum and leaves that document waiting, listed in the ledger; everything else the round left is merged at once. The claims' own lines have no new field.
- On a page or in a folder the links lie in a part of their own (`links.json`), which an older engine neither reads nor writes. The page's index says which parts stand beside which, by the parts' names, so that a preparation knows what to ask for.
- A private repository with a `check.py` of its own gets no links until that `check.py` knows them: `bank_repo.py` looks, and lets the document wait. So the order holds by itself: this repository first, since the shared rules live here and the bank's parity check compares with it; then the bank; the links of rounds played in between wait and are filed then.
- In the bundle a link in force stands on the line of the claim that limits. A reader from before links cuts the field.

*Considered*: a field on the claim (an older engine would drop it, or refuse the claim; and two devices would edit one line); a third standing between sound and contested (the claim is sound: it was the demand that was not); a warning in place of the stop at the close (the dispute's lesson would be lost whenever it was passed over).
