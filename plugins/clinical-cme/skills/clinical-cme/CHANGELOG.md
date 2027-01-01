# Changelog

What changed in each version of the clinical-cme skill, newest first. **Version** entries
describe the skill; **page update** entries describe the learner's page, which upgrades itself
at the next save after a plugin update. Numbers such as #93 are GitHub issues in
[eliaseythorsson/clinical-cme](https://github.com/eliaseythorsson/clinical-cme/issues).

## Unreleased

- **The search over your claims bank makes better use of subject labels** (#802): a claim labelled with both things you
  look for no longer comes after one that only has the words side by side. A bank without labels is searched as before.
- **A dispute you win teaches your claims bank the right thing** (#942). When you show that a round asked for more than
  the evidence supports in that patient, the claim behind it is no longer put in doubt: it was accurate. Your bank
  keeps a link to the claim that limits it instead, and every later round that meets the one is given the other
  first. Correct the dispute afterwards, and the link is taken back. A claim that was itself wrong is put in doubt as before. This round's cards on the claim are held back
  until they are written anew.
- **Your progress review counts disputes by what was at fault**: the claim, the demand made on it, or neither.
- Ask "what have my disputes taught the bank?" to see the links, and take one back if it is wrong. If your bank is a
  repository with checks of its own, links wait until those checks know them; nothing is lost.
- **A reading of a claim counts only for the words it was made on** (#906). When a claim in your bank is corrected,
  the readings of the old wording stay on file and no longer count as agreeing with the new one. No claim changes
  its standing by this. Two devices on different versions: one that is not updated yet still reads your bank. What
  a newer version's round read again, and what its own rounds add to a sub-topic with newer readings, waits there
  until it is updated; nothing of it is lost.
- **A claim can name the publisher's correction it follows**, or say that a printed figure is taken for a slip, so
  that whoever reads it again knows what to compare it with.
- **A dose you showed to be wrong stays in doubt** (#905), also when the round had brought it itself, and when you say so
  with a reflection given in a later conversation. In both cases the dispute did not reach your claims bank, so a later
  round could call the dose agreed again. The bank now holds it as contested: no later round calls it agreed or makes a
  card on it until you settle it, also when its author writes the same claim anew, word for word.
- **A card on what a dispute put in doubt is not handed over with that close**: it is left out of the Anki file and set
  aside in your deck at once, and the closing message says so. Before, a card on a dose was set aside only when the
  next round was prepared.
- A dispute won before this update, on a dose the round had brought itself, is taken up by the next preparation that
  reads the dose in your bank, if your page is set up for signing. Otherwise raise it again should the dose come back.
- **Old signatures in the way of signing**: before they are deleted you are told that what your claims bank has taken
  stays signed, and offered a copy. A close no longer says that signing is not set up while they are in the way.
- **Each helper reads one brief made for the round** (ADR 0050), with the rules the round does not need left out,
  in place of up to 21 files. No rule was reworded. In a usual round the author reads about a fifth less, an author
  sent back about a third less, and one writing the questions while you wait about half.
- **Less for the assistant to read once you have answered**: what the assistant reads about coding and episodes is now read while you
  answer, not after.
- The skill's own page of instructions, which stays in the conversation all round, is about a sixth shorter.
- **What each helper did is kept with the round** (#921): its role, why it was started, its minutes and its
  tokens, how often each kind of fault sent the round back, and how much page text the helpers were given. A figure
  the app does not give is left blank. You see it with your statistics once the round is played; nothing in it says
  what the round is about, and noting it adds no wait. Rounds you already have stay as they are.
- **The helpers read the section of a page they need, not the whole page** (#927). They see the page's headings and,
  whole, each section that holds their words, with its tables, its footnotes and the notes it points to. They are told
  every section that was left out, are shown in short the lines elsewhere that read like a limit on use (a maximum,
  kidney disease, pregnancy), and are told of each footnote sign whose note is not certain. The helper that checks the round still opens every source itself, searches with words of its own,
  reads on where a figure's limits may stand, and may not call something missing after one search.
- **Your statistics say what you waited for** (#922): the start, the questions' feedback, Stage 2 of the case and the
  final feedback each have a figure, for every round and as a median. The time between two messages of one answer
  is yours and is shown apart, and what cannot be named is shown as such. The save and the close stand beside the
  total, not in it. How a round's minutes are counted has not changed, and nothing in the round is different.
- **A false alarm about style no longer costs a second pass** (#924): when the author has seen a style finding at the
  last check and left it alone, the round is not sent back for it. On text changed after that check it counts as
  new. How many were accepted this way is kept with the round.
- **One sentence of the teaching that says too much no longer sends a whole round back** (#925, ADR 0051). The
  checker, who has the source open, may take words like "always" and "the best" out of it or, where it states a fact,
  make its verb weaker; nothing else in it changes, and a dose stands only where its source gives it. It is taken out
  only where no treatment is spoken of. Any other stays, for whoever writes your feedback to correct, and a card on
  it is held back. What decides an answer goes back to the author as before and is checked again: a key, a
  question, a model answer, a second right answer, and any dose, threshold, contraindication or change of a dose
  that its source gives otherwise. Whoever writes your feedback is told of every such sentence, with what its
  source says, and your statistics count them.
- **A round that goes back is worked on only where it is faulty** (#926, ADR 0052). Its author is told which items
  came back and why, with the rules that bear on those faults: a third of what was read before. The other items stay
  as they were, and so does a fact that one of them rests on too. What changed is then checked again, and nothing
  else: an item whose fact was corrected counts as changed though its words are the same. The blind answer is given
  again only to a question that was rewritten.
- **The final feedback of a round with a case arrives in pieces** (#928), so that you read sooner: first the case step by
  step as marked, then its points, then the summary, the reading and the reflection prompt. What it says and its order are
  the same, every mark is set before the first piece is written, and the log holds the feedback as one message. A
  conversation that stops between two pieces goes on with the next one. Where the assistant cannot send while it works, you
  get one message as before. Your statistics give the time to the first words and to the last.
- **A round without a case, or with the case first, gets its feedback in pieces too** (#929): item by item, then the
  summary, the reading and the reflection prompt, in the order you know. A round you end early gets what is left of its
  feedback the same way, with the line on the case.
- **Your claims bank can be asked what speaks against an action** (#937): the search behind a round now also finds the
  facts that limit a test, a treatment or a step that a round asks for, being optional, without evidence, not needed or
  not to be waited for. It is the first part of a larger change (#936), after which a round takes marks for an action
  only when a source supports it for the patient in front of you. The
  bank's index is built anew once after the update, which takes a few seconds behind the scenes.
- **Each round prepared ahead leaves an explanation in your Library** (#930, ADR 0017): 500 to 1,000 words on how
  something behind its items works, such as how a laboratory measures an ion or how a breakpoint is set, whether or
  not it changes a decision that day. It takes the place of the short Under the hood note and keeps that name and
  setting. Every fact in it rests on a source that a second helper has read; a sentence that does not hold is
  narrowed or taken out, or the explanation goes back to its author once, and what is still wrong then leaves
  the round without one. It is sealed until the final feedback is saved, never in the chat, and if you stop before the
  item it belongs to, it stays sealed with it. A round with a basis question has one too. A round written at the
  session, without claims first or without helpers has none. The notes you have stay where they are.
- **No explanation comes back within four calendar months, whatever it is called** (#931, ADR 0017). The author sees what
  you have had and what you have missed, and prefers what is new. After four months a concept may return, written
  afresh for the new case, with every source read again. What you have had is kept in a small file of its own in
  your store, `data/concepts.json`, which starts from your Under the hood notes; only a preparation reads it.

## Page update 6.5.0

- **The Library holds the explanation of each round** (#930), newest first with the round's other reading: its title,
  how long it takes to read, and its text with its sources as links when you open it. **Mark as read** keeps what is
  left. Your older Under the hood notes show as before.
- Settings says what Under the hood now is.
- **You lose marks for an action only if leaving it out would have changed something for the patient in front of you**
  (#938). Before a missing test or treatment is marked down, the examiner now sees what your claims bank holds against
  it, and has to say what would have gone differently. If nothing would, it does not count: no lost score, no gap and
  nothing to work on, no card that tells you to do it, and the feedback does not advise it, now or at follow-up. A supported action that you missed
  counts as before. It also holds for rounds that are already prepared, and adds no step while you wait. The session
  log keeps what was set aside and why.
- **A multiple-choice question has at least two wrong options worth a thought** (#943). Whoever solves the question
  without the key also says which wrong options would tempt a competent doctor and why, and whether the patient's story
  holds a result nobody would have at that point. With fewer than two such options, or an answer that hangs on such a
  result, that question alone is written again, once. If it is no better then, it is marked generously and leaves no gap.
- **A round asks for an action only with its support, or it is optional** (#939). Whoever writes a round now names,
  for each test or treatment it expects of you, the facts that say it should be done in that patient, and what goes
  wrong without it. What lacks either is optional: you are credited when you do it, lose nothing when you do not, and
  the feedback does not advise it. So is an action whose support could not be confirmed; a page that is only out of
  reach for the day takes nothing from what your claims bank holds as agreed. Each action stands by itself, so that
  missing one test no longer costs the mark for another. The author is shown what your claims bank holds against each
  action while the round can still be changed, and a question whose main decision has no support is not written.
  Rounds prepared before this are marked as before.
- **Whoever checks a round also rules on each thing it asks of you** (#940, ADR 0053): whether it should be done in that
  patient, whether you may leave it, or whether it is wrong there. In doubt, you may leave it. It can only take a
  demand away. Such an action is made optional at once and no longer taught, and the round is not written again for it. Only
  when the decision that a question is about does not stand does that question go back to its author, once. Your
  statistics count, for each round you have played, what it asked for and how much of that was made optional.
- **Advice in the teaching and on your cards gets the same look** (#941, ADR 0053): a prepared sentence or a card that tells
  you to do more than the question asks for, the model answer and the discharge plan among them. What is not shown to be
  needed in such a patient is taken out or not advised, and such a card never reaches your deck. A card you ask for in a
  round is looked at in the same way. Cards that you already have are left as they are.
- **A round prepared by this version is read only by this version or a later one** (#936). An older install on the same
  store says that no round is prepared and writes one while you wait; it would have marked you down for what may be left.
  Update each device that you play on. Rounds prepared before the update are used as before.
- **When a message of yours had to be typed again because the app had put several notes round it**, the round keeps the
  form of those notes (how many, their tags, how long, where, whether with a clock time) and never their words (#705).
  It is for whoever maintains the skill and stays in the round's work folder; nothing in the round is different.

## Page update 6.4.1

- **A card set aside after a dispute says so rightly** (#942): the dose or threshold it rests on may be in doubt, or the
  card asked for more than that supports.

## Page update 6.4.0

- **The Signing view says what kind of document each claim comes from**: a guideline, a product text, a trial, a
  systematic review, a review or a teaching article (#800). A claim from before there were types says as much as is known.
- A claim from a review, a textbook or a teaching article is marked **Expert opinion**, signed or not: a signature
  says that the claim is what the source says, not that the source is more than an opinion.
- **New decision points are proposed in the Signing view** (#808), only to the owner of the blueprint and at most two a
  month: one line, with the claims behind it to open. Approve it, reword it or reject it, and undo that until the
  weekly task has read it. The blueprint itself changes only by a pull request after that.

## Page update 6.3.2

- **The day's cards come in a random order**: reviews, overdue cards and new cards mixed, so that cards on one topic no
  longer follow each other because they were written or fell due together. The order is another one each day and stays
  the same through the day, on every device. A card you rate Again still comes at the end.
- When more new cards wait than your day's allowance, those from a gap are still taken first and older ones before
  newer; among the cards of one day it is chance. The older flashcard page does the same (deck 1.7.4).

## Page update 6.3.1

- The small chain of days stands at the top of every view, not only of the sessions.

## Page update 6.3.0

- **The chain of days stands small at the top of the sessions view**, on a computer and on a phone, with its number
  of days. A narrow screen shows the newest days that fit.
- **It climbs**: a step for every day of cards. One or two missed days are a dip, as before. After three or more the
  chain is open for as many days as were missed, its loose end sways a little, and the new one begins somewhat lower.
- **At the end of the day's cards you can look further back**, with the slider under the chain or two fingers on it:
  from three weeks to your first day, where the chain has become a hill.
- **A stronger colour marks each day on which you also played a round**, there and in the chain at the end of the
  day's cards. A round on a day without cards is seen too: the dip stays, in the stronger colour.

## Page update 6.2.2

- **A card you rate Again comes back at the end of the day's cards**, after the new ones too. Before, it could be
  the very next card. Several such cards take turns; one comes back at once only when no other card is left.
  The older flashcard page does the same (deck 1.7.3).

## Page update 6.2.1

- The link to the inbox of the shared claims bank is gone, as that bank is (#839). It was only ever shown to its owner.

## Page update 6.2.0

- **The whole claims bank in the Signing view when it lies in a private repository** (#775, #841), for a bank
  whose weekly task puts its list beside the page. Doses in use and unsigned come first, then claims in doubt with
  every reading, claims that cards wait for, edits suggested from your comments, and the rest, ten at a time.
- Find any claim by its words, source, area, kind or standing, a signed one too, and correct it with **Edit and
  sign**. A comment and a source text can be kept with a claim; they stay on your page.
- A signature counts only for the exact words that were on the screen. When the claim has been changed since, it is
  shown again as it is now.
- A signature settles a doubt only when every reading and dispute behind it was on the screen. They are now shown, also
  for a bank on this page.
- The page then holds your whole claims bank. The view says what to do before you share it.
- What you signed and your bank does not hold yet stands at the end of the view, with its Undo.

## Page update 6.1.1

- **Your claims bank** under Settings (#842): where it is, how many facts it holds, how full it is, and
  how signing is set. New learners get a bank at setup; everybody else at the end of their next round, with a
  message that says so.
- **Signing** comes with the bank, for everybody with a page. Two helpers read each dose and threshold
  separately, and one they agree on is used at once; no physician has checked it unless you sign it. Those in
  use and not signed now stand first in the view, then the claims that cards wait for. The view says what to look for when you check one. Rounds never wait for a
  signature. The reminder comes at most once in seven days. Say "turn signing off" to do without it.
- Signing: the view opens as soon as it is set up, before there is a card too. A fact read in one round is called
  "Checked against its source in one round".

## Page update 6.1.0

- **Signing** (#841): a view where you sign, correct, mark wrong or reject the claims of your own claims bank, those
  that cards wait for first, then those behind your cards. It is optional; ask "set up signing on my page" to begin. In Deck options,
  **Sign claims** opens it.
- What you sign is counted and summed on the page, so that a slip when it is read is noticed (#775).

## Page update 6.0.4

- The Anki file says beside each card's source whether a physician has signed the fact, as the page does (#840).

## Page update 6.0.3

- **Up to three episodes for each point you missed**, when that many are good (#815). An episode or a reading
  suggested before may come again; one you **mark as done** in the Library rests for six weeks first. Marks you
  made before this update count from the day the page first opens your Library.
- The Library keeps the last 400 entries, not 100.

## Page update 6.0.2

- After a rating the page says "**Last card rated** Easy. Back in 32 days.", so that it is not read as being about the
  card on the screen.

## Page update 6.0.1

- **"Quiz me" on an iPhone or iPad** copies the request, to be pasted into a new chat: a link to a chat
  opens in Safari there, not in the Claude app. The link is still beside it. A computer opens the chat as before.

## Page update 6.0.0

- **One page, Folio**: your sessions, cards, progress, blueprint, library, reviews and settings in
  one place, in one design, by day and by night. It takes the place of the page you have, at the
  same address.
- **Your cards are on the page.** A new learner's always were; if you have a CME Flashcards page, your
  cards stay there until they are moved.
- **Take back a rating.** After a rating the page says when the card comes back, with Undo until you
  rate the next one.
- **A rating without a connection is kept.** The next card comes, the page says that one is not saved
  yet, and tries again by itself. It counts once, however often it is tried.
- **The end of the day.** When today's cards are done the page says so, with what comes tomorrow and a
  line for each day you have reviewed. A missed day is a dip, not a break; after three a new line
  begins. A day ends at 04:00, so a review after midnight belongs to the evening before.
- **Signed or not.** Under a card's answer, the source line says whether a physician has signed the
  fact, and when.
- **An icon on your phone**: ask Claude how, or look in Settings.
- **What you once held wrong is kept with its case.** The blueprint can show, beside a topic, what you
  believed and what is right, and opens the question it came from. It never says whether the point
  will come back.

## Page update 5.15.0

- **A setting saved here never undoes another.** Each save changes its own part of the settings as
  they stand, so one made on another device, or before a slow start of the page, stays.
- **A mark of done made without a connection is kept** and goes to your other devices with the next
  sync; two taps in a row both count.
- A session that could not be read says so and opens at the next try, instead of "only the summary is
  stored"; a backup that would lack a session is not saved (one damaged file is named, and does not stop
  it); the session you opened last is the one shown.
- A search says when it could not read every session. By keyboard, opening and closing a session or
  marking an entry keeps your place; small grey text is darker. Dates are shown as text whatever they
  hold. In Settings the arrow keys move between the choices.

## Flashcard deck 1.7.2

- **A card changed elsewhere is never written over.** A deck left open in another window or on
  another device could put the old text back over a rewritten card, or undo a deletion: it now shows
  the card as it is and writes nothing, also when you sign, undo or bring a card back. A statement
  split into cards always makes way for them. Without a
  connection, or when no answer comes, it says that a rating was not saved.
- **Only a rating is a rating.** Ctrl, Cmd or Alt with a digit (another tab) no longer rates the
  card, nor does a key when no card is on the screen.
- A rating waits while you are writing a suggestion, which was lost before. By keyboard the focus goes
  on with the review; links in a source end where the address ends; Hard is easier to read, and the
  ratings wrap when your text is large.

## Flashcard deck 1.7.1

- **A deck left open keeps up.** Back on the page after five minutes or more, the cards are read
  again: a review made meanwhile on another device is no longer written over, and a new round's
  cards arrive without opening the deck anew.
- **An outdated card never comes back before its rewrite.** A card set aside because its guideline
  changed stays aside until the deck has read the rewritten one. A round prepared a second time
  sends its rewrites in a file of their own (the deck reads each file once), and cards whose file
  never reached the deck are sent or asked for again.
- An update of a card that waits for a signature is released once it is signed; a card you ask for
  in the reflection is set aside too when its guideline changes; an old card split into single ones
  is not asked for again; a rewritten card that fails again opens a gap again.

## Flashcard deck 1.7.0

- **Sign, edit or reject a claim on its card (#757).** For a physician with a signing page. The
  back of a new card shows each claim it rests on, with its source: Sign, Edit and sign (the card
  is corrected at once), or Wrong (the claim is disputed with a note, and the cards on it leave
  review). Each takes two taps, with Undo until it is read. It reaches the claims bank with the
  weekly merge. A claim in doubt is still settled on the signing page. A new card on a claim you
  rejected stays out of review. No other learner's deck shows it.

## Flashcard deck 1.6.0

- **Cards marked UNSIGNED (#756).** A physician who signs claims may let cards on doses and
  thresholds that nobody has signed yet into his own deck. Each says UNSIGNED before and after the
  answer, links to its source, and says so in the CSV and in Anki. The mark goes when the claim is
  signed, and the card is set aside when the claim is in doubt. The setting is off by default;
  every other deck is as before.

## Flashcard deck 1.5.1

- **A card you ask for in the reflection reaches your deck (#767)**, also when the round's other
  cards went there before it.
- A suggestion you are writing is kept when the old cards are deleted meanwhile (they wait until
  you send it; Cancel leaves them), and Undo stays
  when there was none left to delete.

## Page update 5.14.0

- **Two kinds of round that take turns (#759).** Under Settings, What goes into a round, a switch
  adds a second round with its own numbers of questions and with or without the case. The page
  shows both estimates and which round is next. Your rounds stay as they are until you change them.

## Flashcard deck 1.5.0

- **Delete any card (#758).** Under the answer of every card, in one tap and whatever its reviews,
  with Undo below the card and Bring back under More > Deleted cards. A deleted card's fact is not
  made into a card again unless you ask for it in a round.
- **Delete all the old cards with several blanks at once**, under More: asked twice, a copy (CSV)
  saved first where the page can save files, and all of them can be brought back. Your one-blank
  cards and their reviews are untouched.
- Existing decks pick this up at the next round that sends cards.

## Page update 5.13.1

- **What Full and Economy say of themselves (#760).** The Settings tab said that Economy checks
  sources on Sonnet and runs well on Sonnet 5.5. Both have used Opus since 8.14: Economy saves on
  what is checked and on the size of the round, never on the model.

## Page update 5.13.0

- **Websites to add (#733).** The Settings tab lists the sites your account's settings refused
  more than once since they were last read, the same sites the close's hint names, so the list
  is there when you have a moment to add them. Each site is on its own line with a Copy button,
  ready to paste under Settings > Capabilities > Allowed websites. A site leaves the list once a
  round reads it, or once you tell your assistant you will not add it. "Which websites should I
  add?" in any chat gets the same list.

## What is new in version 8.16.0

Flashcards are now one fact, one blank: shorter cards, more of them, each with room for a
checked explanation on its back (#664, ADR 0039).

- **One fact a card.** Every new card holds one fact with a single blank, in at most two
  sentences that name the subject and the setting. A regimen becomes a card per fact (the
  dose, the maximum, how often, the trough), and a list is never one blank.
- **An explanation on the back.** A card's context may now run to three sentences: when the
  fact matters, then why it holds or the caveat, on the back and on Anki's Back Extra. The
  checker verifies each sentence after the first against the card's source and removes any it
  cannot; the references are as before.
- **One card of a group a day.** The cards of one subject in one setting (the first two parts of
  their key) are shown at most one a day, so one card does not give the next away.
- **More cards a round.** Up to 40 by default, 20 with Economy (it was 16 and 8, when one card
  could hold six blanks). A number you set yourself stays yours.
- **Your older cards stay.** Statement cards already in your deck keep their reviews. One you
  flag or whose guideline changes comes back as single cards, and the statement is retired.

## Flashcard deck 1.4.0

- One card of a group a day; a card split
  from a statement retires the statement's blanks (#664). Existing decks pick this up at the
  next close.

## What is new in version 8.15.0

The screen that decides whether a claim with a figure needs a physician's signature catches
many more ways of writing a dose or cut-off, and the checks of your guidelines are stricter about
what they file. Behind the scenes, the first parts of a way to read sources without any website
prompt have landed; nothing uses them yet.

- **More figures need a signature** (#565, #627, #642, #650). A number counts as a year only
  when it is the claim's own source year; label numbers with parts (`2,500`, `4.5000`), units
  written against the number (`450ms`, `5mU/L`), fractions (`½`), spelled amounts ("half an
  ampoule", "two doses"), intervals ("every 8 hours", "q8h", "at night") and dose changes
  ("halved", "quadruple the dose") are now figures. On the shared bank this flags 15 more claims
  and loses none. The bank's `check.py` holds the same rule.
- **Your guideline checks** (#579, #629, #639, #570). A `current` with no page read is filed
  as `uncertain` and comes up again at the next check; a tag answered twice is not filed and the
  preparation names it; a successor already on record is no longer overwritten.
- **Claims inbox** (#610, #612, #577, #588). A damaged claims file never stops a save (a warning
  gives the count of lines left out); your own submission is posted by file path where the app
  allows; a submission refused for its checksum can be posted again.
- **Preparation** (#523, #611, #573). It reports how many bank claims it offered, by use; a
  checker finding that is not text no longer stops it; the testing note counts fetches refused.
- **Evidence matching** (#567, #586, #379). The tagged guideline can fill every passage place,
  a page already shown ranks after new ones, and the search without a database now finds words
  exactly as the database does. Open-index answers can differ slightly from 8.14.0.
- **Sources by the shell** (#592, #594, #595, #596, #607). A reader that fetches only listed
  hosts, reads PDFs within fixed time and memory bounds, finds papers by PMID, DOI or PMCID,
  and a check that names the sites your account's settings lack (spec #591; ADR 0038).

## What is new in version 8.14.0

Your round's claims now reach the shared claims bank when the round is saved, and the screen
that decides whether a claim with a figure needs a physician's signature reads years and units
more carefully.

- **Claims inbox: a round's claims are submitted when the round is saved, never when it is
  prepared (#498, #556).** Posting at the preparation would have shown the examiner the next
  round's claims, so the step was skipped and nothing reached the bank. A prepared round now
  carries its own claims and readings; `start` brings them with the round and `save` writes
  `claims_submission.json` from them alone: only the parts answered, nothing of a round prepared
  meanwhile or of a preparation never played. The document carries a checksum that the bank's
  merge verifies, because it still passes through the model on its way to the page.
  `claims_submit.md` says who posts it and when; `preparing.md` no longer has a submit step. A
  round prepared by an earlier version submits nothing.

- **A number from 1900 to 2099 is a year only beside a name** (#557). The figure screen read
  every such number as an edition's year, so a dose or cut-off in that range could be keyed
  without a signature. Now it is a year only next to a guideline's name, and `units` and more
  number words are read; the bank's `check.py` holds the same rule.
- **No web-permission prompt for the helpers' pages** (#555). A hook lets the plugin's own
  helpers fetch the listed guideline hosts without asking, and a fetch it refuses comes back at
  once instead of waiting (ADR 0037).
- **A figure is keyed only once signed, whatever the claim's kind** (#513). A dose or a cut-off
  written down as a recommendation, a mechanism or epidemiology used to escape the rule that a
  dose or threshold carries a key or a card only once a physician has signed it. Now a
  recommendation or mechanism with a figure, and an epidemiology claim with a compared figure
  that is not a share, an age or a count, waits for a signature too, and is read again first
  like an unsigned dose. On the bank today that is 48 more claims (1.4%), about a third of them
  true doses or cut-offs; trial results and test accuracy are not affected.
- **A claim of a point's guideline is titled by its tag** (#447). With `claims_first` on, the
  author's brief now says that a guideline a decision point names in brackets is the claim's
  source title, as written (`ESC endocarditis 2023`, not the publisher's long title), so the
  round's claims join the bank under the name the bank and the guideline checks use. The bank's
  merge also gives a submitted claim the bank's title when its page is a document the bank holds
  (clinical-cme-claims#67).
- **A new edition finds its claims whatever the punctuation** (#447). The claims bank holds a
  guideline under the library's tag (`ACC AHA ACS 2025`: a file name has no slash), while the
  guideline checks name it `ACC/AHA ACS 2025`. A claim's source title is now compared as a tag
  is, with punctuation folded as well as case and spaces, so a new edition lapses its claims and
  two claims of one guideline count as one source. Before, 444 of the bank's claims (39
  guidelines) would not have lapsed when their guideline was replaced.
- **The store is copied once, into an empty folder** (#521). The start of a round now says to
  copy what the store read saved into an empty `<work>/store/` once, as saved, its `data/`
  folder kept as a folder. A session had copied the files both under `data/` and flattened
  beside it; harmless that time (the engine takes `data/state.json`), but a folder left with an
  earlier read could have handed the engine a stale ledger.
- **A round prepared again keeps its earlier claims and readings** (#522). With `claims_first`
  on, the prepared round (`data/prepared.json`) now carries the round's claims and bank-claim
  readings, packed like the rest of it, and an emptied prepared round keeps them. A preparation
  under the same round id (`--replace`, or a prepared round set aside by a settings change and
  prepared again overnight) merges them into its own, a claim or reading it writes anew
  replacing the earlier one. Before, the engine looked for the earlier `data/claims/` files,
  which no step reads into a session, so a replaced preparation's readings (a `disagree` among
  them) were lost without a word.
- **A preparation says when it had no library** (#497). Preparing ahead for a learner whose
  library is a repository, `turn --prepare` hands over one shell line that brings in its topic
  cards and confirmed rows and records whether the repository answered. When it could not be
  reached, or the line was never run, the prepare-only reply says so ("Next round prepared,
  without your library: …"), so an overnight round prepared without the library no longer passes
  unremarked. git never waits for a password in these fetches.
- **A claims-first author can fetch its pages** (#496). With `claims_first` on, the author is
  started as a new agent type, `cme-author-claims`, which carries the fetch and search tools its
  brief (`author_claims.md`) needs; the default author keeps `cme-author`, with no outside source,
  as its brief requires. A claims-first preparation no longer fails its first author and starts
  it again as a general-purpose helper (about 122k tokens and two minutes a preparation).
- **A guideline check's note says only what kind of change** (#506). The tag checker's one-line
  note names the edition, date and kind of change ("amended in place, safety links, 2021–2025",
  "new edition 2024"), never what a recommendation says: no dose, threshold, regimen or
  eligibility. The central notes ship in `templates/guideline_checks.json`, so a recommendation's
  content stays out of the public file; at the filing, the maintainer's `central-checks
  --results` lists for review any note that names a number with a unit, or a dose.
- **Looking up a command reads one small file** (#477, ADR 0036). Each command is described in
  a file of its own, `references/commands/<command>.md` (170 to 8,500 characters), where the one
  table was 64k; `commands.md` keeps every command's options (4.4k). `cme.py <command> --help`
  names the command's file. All of it is generated from the engine's rows and compared by tests.
- **D-dimer is always given in FEU** (#466). Rule 3.4: no item gives a D-dimer in DDU, and no
  key turns on converting between assay units, which tests a lab's reporting convention rather
  than a decision. The lint blocks a DDU label in any file of a round and sends a D-dimer value
  without "FEU" back to the author once; "FEU" joins rule 5's list of abbreviations that need no
  spelling out.
- **A progress review reads less** (#485). A check-in alone reads 16k characters of reference
  text instead of 38k: the deep review's framework (`analysis_framework.md`, with `coding.md`) is
  opened only once the learner has chosen the deep analysis, and the guideline-change check that
  every review runs is a file of its own (`review_guideline_check.md`). The deep review reads 36k:
  the framework's references moved to `analysis_sources.md`, and steps the two review files both
  described are written once. New command `review-files`: the deep analysis reads each session of
  the period without the feedback as sent, which is kept beside it in a file opened only when a
  point needs it.
- **The author reads about 9.5k characters less, the evidence checker about 4k less** (#482).
  Text a role read on every run but needed only sometimes moved to files read when the round
  calls for them: a card's rewrites, suggestions and changed guideline
  (`standards_cards_rewrite.md`, with `cards_rewrite` in the plan), the steps for a learner's own
  library (`author_library.md`, with `cards.jsonl`), the kit's `deeper` block (`evidence_depth.md`,
  with a `depth`) and a requested card (`requests.md` §4, the examiner's). What only the examiner
  uses left `feedback_guide.md` for `grading.md` and `feedback_live.md`; the rulebook's column on
  what `cme.py` checks is `standards_checks.md`; and `author.md` points to rule 8 for the kits'
  Figures section instead of restating it. A round with nothing optional reads 98k characters
  (was 108k). No change to the rules.
- **The ledger and command reference is one file per section.** `state_schema.md` (199k
  characters) is now an index; its sections are files of their own, numbering kept:
  `state_layout.md` (§1), `round_forms.md` (§2–3), `spacing.md` (§4–5), `commands.md` (§6),
  `work_folder.md` (§6.1–6.2), `page_state.md` (§7), `prepared_round.md` (§8),
  `ledger_mapping.md` (§9) and `guideline_records.md` (§10). A lookup opens one whole file
  (15k–63k) instead of a line range of a 199k file, and pointers name the file. No change to
  what any section says.
- **An author writing one part reads only that part's design.** `case_design.md` keeps what
  every item needs; the MCQs and focused questions (§6, §11) moved to `question_design.md` and
  the case formats (§5) to `case_formats.md`, section numbers kept. An author started for the
  short questions alone reads about 3k characters less, one started for the case alone about
  7k less (the round written at the session, where the learner waits for the questions); an
  author writing both reads both, about 0.9k more than before. No change to the design rules.
- **The author reads the optional rules only when the round uses them.** Listening (rule 8's
  section), position notes (rule 12), basis questions (rule 14, now in its own
  `standards_basis.md`) and topic cards (rule 16) are read only when the plan turns each on. A
  round with none of them reads about 107k characters instead of about 119k; one with all of
  them reads the same as before, plus a few lines of pointers. No change to the rules.
- **The author reads 5k characters less.** The parts of the feedback only the examiner writes,
  live (the order of the messages, the gap summary, the figure links, the sibling line and the
  feedback's length), moved out of `feedback_guide.md` into a small `feedback_live.md`, which
  the examiner reads beside it. The author's reading drops from about 124k characters to about
  119k (claims first: 133k to 128k); the examiner reads the same text as before, with about 1.5k
  characters of pointers and headings added. `feedback_guide.md` keeps its section numbers: each
  part that moved points to the new file. No change to what the feedback says.
- **The tag checker reads 10k characters, not 41k.** The rules every checker works to and the
  other routes to a source not reached moved out of `evidence_check.md` into a small
  `checker_rules.md`, read whole by the evidence checker beside its brief and by the tag checker
  in its place. The round checker with a tag list drops from about 73k characters of reference
  text to about 42k; the evidence checker reads the same text as before. `evidence_check.md`
  keeps its section numbers (§3 now points to the new file). No change to what is checked.
- **Opus for every helper, with Full and with Economy (#468, ADR 0035).** Economy's author and
  checker now run on Opus (were: the conversation's model and Sonnet), and both presets are meant
  for Claude Opus 5.5 or above, so a round started in Sonnet is warned about with Economy too.
  Measured on 2026-12-14 on the owner's past items, for the solver's check: Opus answered 114 of
  114 correctly, Sonnet 109 and Haiku 107, and the two cheaper models missed the same items every
  time. Economy keeps its other savings (a smaller mix, fewer cards, only the key claims checked).
  The helper agent types now set `model: opus` and skip loading CLAUDE.md files they do not need
  (`omitClaudeMd`).
- **Claims first, cheaper and faster (#452, ADR 0034).** Measured: every helper costs about 60k
  tokens before it reads anything (the app's own start-up), so the number of helpers decides a
  preparation's cost more than its briefs. With `claims_first` on: **one checker for the whole
  round** (`round_check.md`) in place of a claims checker, a solver and an item checker a part
  (six or more helpers), solving blind first, then the claims of all parts in one batch, then the
  items, and the round's tag list; **one teaching block per rubric element** (at most 90 words of
  facts with their claim ids) in place of finished text for every mark, the examiner writing the
  feedback on the mark from it; a checked bank claim is **read again 15% of the time** (was 50%),
  so a round looks the bank up rather than re-checking half of it. With Full, the **author runs
  on Opus**, not on the conversation's model (a conversation on Fable made the author its most
  costly helper). Today's path (setting off) is unchanged but for the author's model.
- **Helpers start as the plugin's own agent types (#452).** The plugin ships `cme-author` (Read,
  Write, Edit, Bash) and `cme-checker` (those and web search and fetch); `next.helpers` names
  them as `agent`. A general-purpose helper inherits the session's whole tool list, about 60k
  tokens before it reads anything; an agent type with two tools measured about 13k. A session
  without them starts a general-purpose helper, as before.

- **Default blueprint: one tag for the 2022 EULAR infection screening recommendations (#445).**
  Three points (ID-12b#3, ID-15b#1, ID-15b#2) cited the document as `EULAR infections 2022`, two
  others as `EULAR infection screening points to consider 2022`; all five now cite the latter, so
  a library holding the document under that name gives all five a card. Its duplicate records
  in the guideline checks and the open sources are gone. A ledger keeps its own blueprint.
- **"Process my comments": the owner's private comments become suggested edits (#436, part of
  #420; ADR 0033's amendment).** With the setting `claims_signing`, `open` also prints
  `claims_signing`: the page's slug and `comment_review`, where the bank keeps the procedure
  (`tools/comment_review_prompt.md` in clinical-cme-claims). When the owner says "process my
  comments", the assistant follows it (`requests.md` §1): each new private comment that asks for a
  change to its claim (a link, a full-text link, the locator, the source or the statement) is
  verified against his passage, the guideline on his computer or the claim's link, and drafted in
  our own words as a suggestion on his signing page, which he accepts (an edit, signed) or rejects
  there. The same runs as his own scheduled task before the nightly merge. Nothing reaches the
  bank but what he accepts; comments and passages stay on his page. The signing page shows each
  suggestion on its claim's card, old beside new. Nothing a learner sees changes.
- **Setup says what claims first shares (#428, part of #420; ADR 0033).** Onboarding (§2, only
  for a learner the bank's owner invited) and the settings flow (`requests.md`, Claims first) show
  two short paragraphs: with claims first on, every round's checked claims, in our own words with
  their sources, always go to the public claims bank through the inbox page; nothing about the
  learner goes in; the owner sees who submitted what; and each preparation also reads up to three
  bank claims again (about a minute; on by default, `claims_reread` false turns it off). Asked
  for without an inbox page, claims first runs locally and nothing is sent. Text only.
- **The owner's own rounds read his signatures at once (#427, part of #420; ADR 0033).** A new
  setting, `claims_signing` (the slug of the owner's private signing page; null, the default: no
  page), which keeps a round prepared ahead. With it, `claims` also prints `signed`: where to save
  the page's signatures (`W/claims_bank/signed.json`, `{merged_through, signatures}`) and how to
  read them (the page's `signatures` collection, and `merged_through` from its `data/queue.json`);
  `turn --prepare` hands it over with the fetch. `claims --fetched` applies the signatures made
  after the last merge over the bank's claims, in time order, before it works out what each may be
  used for: a signature signs the claim on its date, a withdrawal withdraws it, a dispute opens a
  dispute (no key or card until settled); one out of form or of no claim read is skipped, a file
  that is not JSON refused in one line (in `turn --prepare`: removed, and the preparation goes on
  with the bank as merged). New module `claims_signing.py`. The owner's later decisions (ADR 0033's
  amendment): a signature may also be an **edit** (signed at once or not) or a **public comment**,
  applied through #426's `claims_reduce` `edit` and `comment`; a claim's `history` and `comments`
  never go into `claims_plan.json`. His **private source passages** (his page's owner-only
  `private` collection, saved as `W/claims_bank/private.json` as `claims` says) reach his own
  author as `private_passage`: evidence, never quoted, never sent; private comments stay on the
  page. Nothing a learner sees changes.
- **A round reads bank claims again, and may key on them (#422, part of #420; ADR 0033).** With
  `claims_first` on, `claims` also fetches each sub-topic's readings file and counts its readings.
  It draws which bank claims this round reads again. The draw is seeded by the claim and the
  round. The rates are 50% for a checked claim, 10% corroborated once, 2.5% corroborated twice or
  signed, and every contested claim. With the new setting `claims_reread` (on by default; a
  `settings` change, content-neutral), three more due claims are read: doses and thresholds not
  signed first, then the least recently read, a signed one about one in ten, taken only from the
  files already fetched. `claims_plan.json` says for each claim whether it is read again
  (`reread`, `reread_why`), what it may do now (`uses`) and once confirmed (`if_confirmed`, a key
  included). Those claims go on the claims checker's list; the others are used as they stand
  without being read. `author_claims.md`, the plan's note and the author's brief (which now names
  `claims_plan.json`) say plainly that a bank claim this round reads again and confirms may carry
  its key, and that the bank claim's id is preferred to a topic card's row with the same fact. At
  `finish-prepare` every bank claim the checker read becomes a reading in the bank's format in
  `data/claims/<round>.readings.jsonl` (a file of its own, as the bank's `check.py --submission
  CLAIMS --readings READINGS` takes them). The round is named there by the HMAC/SHA-256 of its id
  under a random secret, which the ledger keeps privately (`claims_secret`, never published or
  printed). `checks.bank_claims` counts the bank claims cited, read again, confirmed, disputed,
  unreachable and the extra ones. With `claims_first` off nothing changes.
- **Checked again after the revision; only what is still found is shown (#423, part of #420).**
  With `claims_first` on, after the author's one revision `turn --prepare` checks the round once
  more before it is kept: the item checker again (no web), the claims checker on the claims the
  revision added or changed, and the solver only where a stem changed; the first pass's files are
  set aside (`<name>.first.jsonl`), and `finish-prepare --revised` shows only what the re-check
  still finds (no more findings from before the revision). A sentence of a teaching block (`hit`,
  `partial`, `missed`, `decisive`, `differential`, `pearls`, `deeper`) still found unsupported or
  overstated is taken out of the kit by the engine (not the block's only sentence); a key's
  sentence is never taken out but shown to the examiner. `checks.cut` counts them. Never a second
  send-back. A new lint: a word of rank or comparison (main, only, first-line, best, always …) in
  a sentence whose cited claims do not hold it is blocking in a key's prose and a warning in a
  prepared block; after the revision a key's is shown to the examiner, never a stop ("only" before
  a figure is not counted). `author_claims.md`: a check of each sentence against its claims before handing
  in, and a decision point the bank covers preferred where the plan leaves it open. With the
  setting off nothing changes.
- **A round's claims and readings, submitted to the claims inbox (#426, part of #420; ADR
  0033).** A new setting, `claims_inbox` (null by default; the slug or claude.ai link of the inbox
  page the bank's owner shares by name with invited learners), content-neutral. With
  `claims_first` on and an inbox set, a stashed preparation that wrote claims or readings writes
  the round's submission (`{round, created, claims, readings, engine}`) to
  `next/claims_submission.json` and prints `submit` (`turn --prepare` passes it on): after the
  publish, the assistant posts it to the inbox page's database under its own id
  (`preparing.md` §2). The engine never goes to the network; a refusal holds nothing up. The
  owner's nightly job merges what passes the bank's check into the claims bank.
  Nothing a learner sees changes.
- **A physician edits or comments on a claim (#426; the owner's decision of 2026-12-14).** The
  claim format gains `history` (earlier versions, each `{at, statement, source, locator, url,
  fulltext_url}` as it was) and `comments` (`{at, note}`), the bank's own fields, checked like a
  claim's text, never in a submission and never in `claims_plan.json`. `claims_reduce` gains `edit` (a physician's new
  statement, source, locator or links: the claim keeps its id, its earlier version goes on its
  history, the edit must pass the entry check; with `sign` it is signed on the edit's date,
  without it reads as checked until read again or signed) and `comment`. The demote rule counts
  only readings after the latest signature, as before.
- **Readings, corroboration by any later round, signing by any physician and reading claims
  again (#421, part of #420; ADR 0033).** The claim format (`claims_format.py`, which the claims
  bank's `check.py` copies) gains a reading: a claim's id and point, the round as an anonymous
  hash (never a name), the date, `agree` or `disagree`, and what it read when it disagrees, kept
  beside the claims in `readings/<DOMAIN>/<sub-topic>.jsonl`. A claim may carry `fulltext_url`
  (an open full-text copy), `round` (the round that wrote it) and `signed` (its latest
  signature's date). Every url is https and names no private, loopback or link-local address; a
  submission over 1 MB, or past 300 claims and readings from one submitter in a day, is refused.
  The rules: any round that did not write a claim corroborates it, once a round, and the bank
  counts agreeing and disagreeing readings; a claim not signed read differently is contested at
  once (its readings are counted, never settle it); any physician signs any claim; a weekly
  `demote` takes a signed claim to contested when at least three later rounds read it differently
  and outnumber those that agree, and until signed again it may do what a corroborated claim may.
  `claim_uses` follows ADR 0033 (checked: teach only; corroborated: a key; a dose or threshold:
  a key or card only when signed; contested: nothing until read again) and counts the asking
  round's own reading; `claim_reread_rate` (50%, 10%, 2.5%, 100%) and the seeded `claim_reread`
  say whether a round reads a claim again. Nothing a learner sees changes yet.
- **A round's checked claims, written out (#405, part of #394).** With `claims_first` on, when
  `finish-prepare` stashes the round, the round's own claims that the claims checker confirmed
  (as it read them) go into the publish set as `data/claims/<round id>.jsonl`: one claim a line in
  the claims bank's format, standing `checked` on the job's date, `origin` `round`, the author's
  own fields left out, each with an id made from its point, statement and url (`rnd-` and 16 hex
  digits of a SHA-256), so that the same claim has the same id in every round and the author's
  `qc1` never collides. A later step submits the file to the bank; nothing is sent now. A claim
  changed, overstated, unreachable, without a verdict, changed after it was read, from the bank or
  the library, or one the bank's entry check would refuse is not in it. `finish-prepare` prints
  `claims_out` (counts and the file's name). With the setting off nothing is written.
- **Three checks in place of the checker when rounds are written claims first (#404, part of
  #394).** With `claims_first` on, `turn --prepare` starts per written part, in place of the
  questions' and the case's checker: a claims checker (`claims_check.md`: each new claim, and each
  bank claim cited that is only `checked`, against its own page, asked without the expected figure;
  a corroborated or signed bank claim is not read again), a solver (`solver.md`: only the text to
  present, never the key; its answer and a review of the item) and an item checker (`item_check.md`,
  no web, after the solver: every factual sentence against its claims, a key resting on a fact
  logged as missing, claim ids where the learner reads, the solver's answer against the key).
  `finish-prepare` writes the evidence files from their files: a changed or overstated claim, a
  sentence beyond its claims or a second defensible answer sends the round back to the author once,
  then the round is kept and the draft shows each finding to the examiner above the block it names. A key on a
  claim a round may not key on (a dose or threshold not signed; tier 3 without a second source and
  a signature) is kept and marked "expert opinion, not yet signed"; cards on such claims are not
  released; the cards' check is made from their claims. With claims first the round is no longer
  written in two parts. Off: nothing changes.
- **The engine hands a plan its claims (#401, part of #394).** With `claims_first` on, a new
  command, `claims --work W [--plan P] [--fetched]`, writes the lines that fetch the claims bank's
  file of each sub-topic of the plan (`raw.githubusercontent.com/eliaseythorsson/clinical-cme-claims/main/claims/<DOMAIN>/<sub-topic>.jsonl`
  into `W/claims_bank/`; the engine never goes to the network), and with `--fetched` reads them
  into `claims_plan.json` beside the plan: per item, its sub-topic's claims in use with what each
  may be used for (key, teach, card and why not, as the claim format's `claim_uses` says), the
  claims that hold for each numbered decision point, and the contested, withdrawn and lapsed ones
  set aside by id only. A sub-topic with no file has no claims; a file that fails the format is
  refused in one line. `turn --prepare` runs both before the author starts (`next.fetch`: a shell
  line and a count; a file `claims` refuses is removed without naming it, and the preparation goes
  on without its claims). Off: nothing changes.
- **No partial blocks to prepare when rounds are written claims first (#403, part of #394).**
  With `claims_first` on, a kit of a round prepared ahead holds a `missed` and a `hit` block per
  rubric element and the lint no longer asks for `partial`; the draft gives a partial mark the
  `missed` block, headed by a line asking the examiner to cut it to what the answer lacked. Off,
  and for a round written at the session, nothing changes.
- **The claims-first author (#402, part of #394).** With `claims_first` on, a round prepared ahead
  is written to a brief of its own, `author_claims.md`: the author reads the item's claims
  (`claims_plan.json`), fetches pages only for what they lack, writes new claims to
  `claims_<part>.jsonl`, and ends every factual sentence of a key, a prepared block or a card with
  its claim ids (`[qc3, qc7]`; a card's on a `claims:` line). `keys` and `finish-prepare` block a
  factual sentence without them (`standards_lint.md`, claims first), and `draft` takes the ids
  out before the examiner sees a block. Off, and for a round written at the session, nothing
  changes.
- **A setting for writing rounds from checked claims first (#398, part of #394).** `claims_first`,
  off by default and not shown to learners yet: a ledger without it reads it as off, and
  `settings` takes true or false. Nothing acts on it yet.
- **The claims bank's format, held once (#400).** A new engine module, `claims_format.py`, holds
  a claim's fields and the check every claim passes, the reader of a bank file or a submission,
  how a claim's standing changes (checked, corroborated, signed; contested, withdrawn, lapsed)
  and what a round may do with it. Nothing a learner sees changes yet: no command uses it.
- **Your library is reached without `gh` (#386).** Where the GitHub command line is not signed in,
  or its token has expired, the files of a library kept in a repository (topic cards, confirmed
  rows, the papers list and, on a miss, the database) are fetched with git instead, one file at
  a time, and the confirmed rows and papers list are written back the same way. Before, such a
  session checked every claim on the web.
- **A round is prepared a few minutes sooner (#387).** With short questions and a case, the
  author writes the questions and their feedback first; their sources are checked while it
  writes the case, and the case's sources as soon as the case is written. Before, both checks
  waited for the whole round. The questions are still written before the case, and the case is
  kept clear of them as before.
- **Fewer flashcards thrown away, and checked faster (#390).** With a library of your own, the
  author looks each card's fact up there before writing it, and the checker asks the library
  for every card before searching the web. Before, a third of the cards were dropped, most
  because the source said something else.
- **The library fetch runs where a safety check guards removals (#392).** git now works in
  a folder of its own in the work folder, named in full: some assistants' shells refuse a
  removal by a shell variable, which stopped the fetch.
- **"Make me a fresh round" (#390).** A prepared round can be set aside on request and a new one
  prepared; the old one stays usable until the new one is ready.
- **Testing mode's store check no longer flags the page as unsaved (#390)** when the page is
  served inside the app's own wrapper.

## Page update 5.12.0

- **A Your tools tab (#439)**, shown only to a learner who has set up something beyond rounds
  (claims first, a claims inbox or signing page, a library of their own, or scheduled tasks
  noted in the profile); everyone else sees the page as before. It lists your pages (this page,
  the signing page, the claims inbox) and your repositories (your library, the claims bank, the
  skill's source) with a line on what each is for, the settings that bear on them, your scheduled
  tasks, and the things you can say in a chat. The page cannot see scheduled tasks: the assistant
  notes them in a new profile field, `tools.tasks` (`settings --profile '{"tools": {"tasks":
  [{"name", "when", "what", "needs_mac"}]}}'`), which keeps a prepared round.

## What is new in version 8.13.0

The evidence library rebuilt so that each part of it is held in one place (#366). For you as a
learner a round works as before; what changes is under the hood, and one step for the owner of a
library repository:

- **One module owns the library's format.** A row's fields, the database's columns, the topic
  card's row, the file names and their versions are written once (`library_format.py`). A row now
  also keeps its grade as printed ("1B"), and a library or cards file from a newer build is read
  for what the plugin knows, with a line saying to update the plugin.
- **A graded guideline's certainty is kept.** The "B" of a "1B" reached every library as an empty
  level; it is now the row's level.
- **An agreed reading is no longer called confirmed.** A row the rule and a model read alike is
  `agreed`; a row a checker read against its page is `confirmed`. Both settle a claim at the first
  step, and the round's counts keep them apart.
- **One call reads a guideline** (`read_guideline`): every pass in order, so the command line
  shows exactly what the library would hold.
- **Three index readers, one answer.** The database, the lines and the topic cards are read
  behind one interface, and one test suite checks that they give the same answers.
- **Kept model answers are read in one place**, each kind with its file, key and staleness rule;
  the files and their hashes are unchanged, so no answer has to be asked again.
- **The tests are grouped by what they test**, no longer by the issue that added them.

**Important for a library repository built from the template:** its workflow must download
`library_format.py` as a **third file** beside `evidence_index.py` and `evidence_rows.py`, or the
build stops with a message saying so (`docs/personal-library.md`, Updating an existing library).

The ledger's format and the learner's page are unchanged.

- **Tests grouped by interface** (#374; for developers). The evidence tests named after the issue
  that added them (`test_evidence_rows_330` ... `_360`, `_summary_pages`, `test_evidence_passages_340`)
  are regrouped: one file per family (`test_evidence_rows_nice`, `_graded`, `_esc`, `_bts`, with
  `_ai`, `_generic` and `_second` as before), reading a PDF and tidying
  (`test_evidence_rows_reading`), twins (`test_evidence_twins`), the passages read through the
  rows' fixes (`test_evidence_passages`), abbreviations and context, kept answers. Each test's code
  is as it was; the copies of the loader for the root scripts are one helper,
  `conftest.load_script`.
- **Kept model answers: one section reads every kind** (#373; for developers, nothing changes in
  a library). `evidence_rows.answers(folder, kind)` reads each answer the library folder keeps (the
  model's rows, abbreviations, context, settled disputes, the card pass, paraphrases) with its
  key, staleness rule, problems and to-do list; the card pass and the tester export read through
  it. The files and every hash are as they were; the two functions both named `text_sha` now
  have distinct names (`wording_sha`, `words_sha`). A library build with a blueprint but without
  `evidence_rows.py` beside it now writes its passages and says the topic cards need it, instead
  of stopping.
- **Evidence index: three readers behind one interface** (#371; for developers). The engine's
  `Index` is answered by the database, the lines (the fallback without FTS5) and the topic cards
  alike (`rows_of`, `row_by_id`, `page_passages`, `candidates`); the topic cards no longer pose as
  a lines index. One test suite asks all three the same questions.
- **Library rows: a graded row's certainty is its level** (#366 wave 0). A graded row's
  certainty ("B" of KDIGO's "1B") reached every library as `level: None`; the library now holds
  it as the row's `level`, as every family names the evidence's grade.
- **Evidence library: an agreed reading is no longer called confirmed** (#370, ADR 0030). A row
  the rule and a model read alike when the library was built (`read_by` `rule+ai`) now has the
  status `agreed` in `evidence-match` and `topic-cards`; a row a checker read against its page
  stays `confirmed`. Both settle a claim at the first step, and both go stale when the claim
  cites a newer edition. The checker's `Settled by:` says `agreed reading` for one, and
  `finish-prepare` and the simulation report count it apart from `confirmed row`. The build no
  longer writes `confirmed` on an agreed reading; a library built before reads the same. A
  tester's export of a `rule+ai` row the owner confirmed reads as agreed too (it still settles at
  the first step).
- **Evidence library: one function makes a guideline's rows** (#372; for developers, nothing
  changes in a library). `evidence_rows.read_guideline` holds every pass of a guideline's rows
  in order (family, reader, tidy, the model's reading, twins, settled disputes, context,
  abbreviations), and `evidence_index.py` only calls it; what is particular to one guideline's
  file is one table (`DOCUMENTS`). `evidence_rows.py nice|graded|esc|bts FILE` now shows what
  the library would hold, `--raw` the rule's reading alone. A library built before and after
  is the same, byte for byte.
- **Evidence library: one module holds its format; a library's workflow needs a third file**
  (#369). The row's fields, the database's columns, the topic card's row, the library's file
  names and their versions are held once, in the engine's `library_format.py`. A row now keeps
  its grade's marker as printed (`grade`, beside `level`), and `evidence-match` and `topic-cards`
  give it. The topic cards hold the plain row (`cards.jsonl` version 2; cards built before are
  still read). A database or cards file from a newer build is read for what the plugin knows,
  with one line saying to update the plugin. **A library repository's workflow must download
  `library_format.py` as a third file** beside the two scripts, or its build stops
  (`docs/personal-library.md`, Updating an existing library).
- **Topic cards: a pair answered "none" or in part is asked again with wider candidates**
  (#364). Where the card pass found no row that governs a point, or its note says part of the
  answer is not among the candidates ("probably elsewhere", "only the first part"), the pair's
  candidates grow by up to 10 rows: those offered to the other points of its sub-topic that cite
  the same guideline, the rows beside the ones the answer kept (under the same heading, as a
  recommendation table's other rows) and the rest of the point's own match over the whole
  guideline. The
  pair is asked again (`card-todo`) with them; its earlier answer stands until then. Other pairs
  keep their candidates. The summary's `cards.pass` counts the pairs `reopened` and those whose
  answer to the wider candidates stands (`widened`).
- **Default blueprint: four citations name the right document** (#362). The three
  intra-abdominal infection points are treatment, which the IDSA 2024 update (evaluation only)
  does not cover: they cite the Surgical Infection Society's 2024 update (`SIS cIAI 2024`). The
  two points on contrast (hydration, metformin) cite the ESUR Contrast Media Safety Committee's
  recommendations on post-contrast acute kidney injury (`ESUR CMSC PC-AKI 2018`), not its 2025
  papers on hypersensitivity. There is no 2025 EASL guideline on primary biliary cholangitis: the
  point cites `EASL PBC 2017`. `ESCMID/EUCIC decolonisation 2024` exists and stays; the open
  evidence index now finds it (its title spells the societies out, and it has its DOI).
- **Library rows: a graded guideline that failed now reads** (#360). Fleischner 2017 gave no
  rule rows: a grade marker read only in part left the search for the next statement starting
  inside a line, and the hyphen there was taken for a bullet, which stopped the document. A
  label is now only one at a line's start, and a certainty printed as a range with a hyphen
  ("low- or very-low") is read whole; the guideline gets its 15 rows, and no other document's
  rows change.
- **Library rows: disputed rows settled on their page** (#358). A row two readings disagree on
  (the rule's and a model's, or two copies of a recommendation printed twice) can now be read
  against its page image and the answer kept in the library folder as `_rows/_settled.jsonl`.
  The build applies it while the row and its disputed kinds are as they were: the row is
  confirmed as it stands, or with the other reading's or the page's wording and grade (its
  `read_by` then `page`), or left out where the page shows it is no recommendation. An answer
  whose row or kinds changed (a new edition, a rule that now reads it otherwise) is stale and the
  row stays disputed. The build's summary counts what the answers did (`rows_settled`).
- **Library rows: more of the faults the model passes saw** (follows #348). A word printed
  with a hyphen that a line's end broke at that hyphen gets it back in every row, the rule's and
  the model's ("widget-based", not "widgetbased"), but only where the guideline prints the word
  with its hyphen inside a line and never without: a hyphen the guideline does not print is
  never put in. SSC 2026's statement boxes no longer have their status column ("New",
  "Carryover", "Revisit" and its longer notes) read into the statement, even into a broken word.
  ESC/ERS PH 2022 rows that end without a full stop now end before a recommendation that opens
  with an abbreviation, so two recommendations and a sub-heading are no longer one row. An ESGE
  statement's number before a sentence that does not open with "ESGE" is its number, not its
  first word. A recommendation printed twice whose copies differ by a drug or another run of
  words only one copy adds is now found as a twin (disputed) too, unless the two are numbered
  statements of their own; "d", "wk", "mo" and their long forms count as the same. Rows whose
  wording changed get new ids.
- **Papers worth adding: the monthly job** (#278). For a library's owner, a monthly scheduled
  task (Part C of `docs/maintaining-guidelines.md`; the maintainer's `maintain.py
  monthly-papers`) looks, for the sub-topics studied in the last month, for trials and
  meta-analyses newer than the guideline the sub-topic cites, and adds those meeting a criterion
  (a trial or meta-analysis in a leading journal, it contradicts a library row, a later
  guideline bases a strong recommendation on it) to the same `suggested.jsonl` a round's close
  keeps, each with its criterion, under the same cap of five a calendar month, the closes' and
  the job's counted together. Nothing changes in a round.
- **Default blueprint: each guideline cited under one tag** (#350). Eleven decision points cited
  a guideline under another spelling than the other points (`ESC/ERS pulmonary hypertension
  2022`, `ERS/ATS non-invasive ventilation 2017`, `NICE nutrition support CG32`, `EULAR PMR/LVV
  2025`, three forms of NICE NG12), so a personal library found no document for them although it
  held it; they now use the form the others use. NICE NG12 is cited as `NICE NG12 2015, updated
  2026` (its April 2026 update changed recommendations the blueprint cites), and NICE CG50, cited
  without a year, as `NICE CG50 2007, updated 2019`. Five guidelines cited under two names for
  one paper (the same DOI) now take the name of the library's file: `EHRA DOAC practical guide
  2021` (was also `EHRA NOAC 2021`), `EASL ALD 2018`, `ESCMID bacterial meningitis 2016`, `ESO
  ICH 2025` and `ESMO VTE 2023` (17 more points). The central check records follow the tags
  (the two new tags checked 2026-12-11), the open evidence index lists each guideline once, its
  ESC SVT 2019 entry points at the guideline's own DOI, and tests keep every guideline under
  one tag form and each DOI under one tag.
- **Library: a "checked" mark for a flagged file** (#285). A file the build lists under `check`
  (it reads as an erratum or a summary, or is short for a guideline) that you have found to be
  the full document is kept off the list by its entry in `library.json` with
  `"checked": "<the file's sha256>"`; the summary lists it under `checked`. The mark holds for
  that file only: a replaced file is looked at again.
- **Library rows: faults the model passes saw** (#348). A recommendation a guideline prints
  twice whose copies differ in a figure, a grade or a word is **disputed** on both copies
  (`twin`), the other copy beside it, so that the checker reads both pages; copies that are the
  same are listed only. NICE rows no longer take in the table, box or diagram after them, a
  page total below the footer, or the sub-headings after their last sentence; a list goes on
  after an item's date; numbers set one under another before their texts each get theirs (a
  deleted recommendation gives no row); a recommendation that only points to other guidance is
  `see`, not `offer`. ESC rows lose the footnote letters and reference numbers printed raised
  after a word (read by their place and size on the page), a table's sub-heading read into a
  row's start, and a section taken from the table before. An abbreviation list read into a
  graded statement is taken out. Abbreviations: a guideline's list no longer runs one entry's
  long form into the next, a reference list's titles give no long forms, a long form the row
  already gives is not written again, a short form is not looked up without its last capital,
  and "b.i.d", "Qp:Qs", "Vmax" and "A&E" are found. Rows whose wording changed get new ids.
- **Papers worth adding** (#277). A claim the evidence check settles on the web from a trial,
  meta-analysis or review names the paper on a `Paper:` line of its block (`evidence_check.md`
  §4: DOI or PubMed id, kind, journal, year, first author, acronym, the library row it
  contradicts). When the learner keeps a library, `close` keeps those papers in a running list,
  `suggested.jsonl`, beside the library's index (brought in before the close, merged with a
  fresh copy by `evidence-confirm --merge-papers` before it goes back), and the close message
  gets one line naming the papers worth adding, each with the criterion it met (a trial or
  meta-analysis in a leading journal on a blueprint topic; it contradicts a library row; it
  settled claims in two rounds), its link and the file name to save it under
  (`<first author> <journal> <year> <acronym>.pdf`): each once, at most five a calendar month.
  No library, or no paper: nothing changes.
- **Topic cards: a row the card pass kept stays a candidate** (#339). When the candidates of a
  point change, the rows an earlier answer kept for it (those the guideline still has) stay
  among them, after the eight where the match no longer ranks them there, so asking the point
  again can keep them; the point is asked once more, and until then its card is the one the
  earlier answer made. The answers now name their point and guideline beside their key, so a
  later change of candidates finds them, and each kept row's wording by a short hash, so a row
  read again since is left off that card rather than shown with a paraphrase of its old wording;
  answers written before are read as before.
- **IAP 2025: rows from the body only** (follows #344). Its summary table (pages 4-7) gives the
  body's numbered statements again in wording of its own; the rule read both, kept the summary's
  copy and left out the body's, so the rule's and the model's readings disagreed. The rule now
  leaves those pages unread for this file, and its rows are the body's; every statement of the
  summary was checked to stand in the body with the same grade. No other guideline's rows change.
- **Library rows of graded and BTS guidelines read twice** (#344). A guideline whose statements
  end in a grade marker, or a BTS guideline, can now be read a second time by a model, as ESC
  guidelines are: where the rule and the model read a recommendation with the same strength,
  certainty and wording, its row is `rule+ai`, confirmed; where the rule cut a row and the
  model read it whole, the model's wording is kept; a different grade, figure or wording is
  listed by page and kind for a check of the page, and the row stays unconfirmed and
  **disputed**; a row only the model read is `ai`. A row only the rule read is left out only
  where its wording is the model's rows' cut up; otherwise it is kept, disputed where the model
  read its page and has nothing like it, or where another copy of the statement is worded
  otherwise. Agreement now also needs the same decimal points, minus and plus signs, and a
  number only one reading has counts as a difference unless it stands where a reference
  number does. The maintainer's brief is `docs/graded-ai-pass.md`.
- **A disputed row says so** (#344). `evidence-match` gives a library row that two readings
  disagreed on with `disputed` (the kinds: strength, certainty, figures, words, rule only) and
  the other reading's wording (`second_text`); the checker reads its page before settling
  anything from it (`evidence_check.md` §3), and a figure the page leaves in doubt is not
  settled from the library. A tester's export carries neither wording.

## What is new in version 8.12.0

- **Library passages read with the rows' sign fixes** (#340). The passages a check reads on a
  miss now have the same signs, micro signs and powers of ten put right as the rows: a symbol
  font's glyphs and a file's control characters, a comparison sign a font garbled, and a power
  of ten whose exponent the page printed raised ("×10⁹"). One kidney guideline's comparison
  signs set in other glyphs read as the signs, and a power of ten whose exponent was read on a
  line of its own gets it back, in passages and rows (four rows' wording changed: those without
  a number get new ids).
- **Library rows: faults left after #336** (#338). A sentence whose items each carry a grade
  keeps its verb after the last one (a row cut there could say the opposite); a statement of
  two sentences in a boxed recommendation, or in a summary table, is read whole; an evidence
  level printed as a range ("low to very low", "LoE 1-2") is read whole, and a list's items
  graded on their own have their stem as `context`. A micro sign printed as "l" and one
  guideline's comparison signs printed as other characters read as the signs; a journal's
  running title on every other page, a table set inside a BTS recommendation and the text
  after a BTS good practice point are left out. "AS" and other short forms that are also
  English words are written out where the guideline's legend defines them; a regimen's code
  of one capital ("Rd") is written out. Rows whose wording changed get new ids.
- **Library rows read whole where a statement is graded in parts** (#336). A separately graded
  sentence of a numbered statement keeps the statement's number and has the statement as its
  `context`; a row that refers back ("This applies also to ...") has the sentence before it. A
  row read from inside a sentence (a first word set apart, a drop capital, a heading in small
  letters, a list without a colon) is mended; a summary table's row no longer starts with the
  footnote or heading above it; a NICE row's `section` is the heading of its own chapter, with
  its whole title. A drug regimen's code is written out from the letters the guideline gives
  for each drug, or asked of the abbreviation pass as a regimen. Rows whose wording changed get
  new ids.
- **Library rows carry the strength and figures as printed** (#334). A NICE row's strength now
  comes from the main verb of its recommendation, not the first verb-like word ("If ...,
  consider" is `consider`; "should not be given ... unless" is `do not`); an EASL statement
  that prints only its level and the panel's agreement has no strength (the agreement is not
  one), and EASL's "open recommendation" reads `open`. A power of ten printed with its exponent
  raised reads "10⁹" instead of "109". A NICE number set above another before their texts gets
  its own text; a closing summary's cut-short copies, a journal footer or figure caption inside
  a statement, an ESC table row run into the one before it and reference numbers on a unit are
  left out. Rows whose wording changed get new ids.
- **Library rows keep the signs a font hid** (#330). Where a guideline's font sets a sign as a
  letter or a character with no name (a micro sign read as "m", so "µg" became "mg"; at least,
  at most, plus-minus, times, a dash or a tilde), your library's build now reads the sign, each
  font and file compared with its pages. ESGE guidelines are read column by column, so their
  statements no longer take in title-page text or a neighbouring statement, and a statement of
  an earlier edition printed beside the current one is no longer a row. Rows whose wording
  changed get new ids.
- **Topic cards can hold only the rows that govern their point** (#310). Where your own library
  ran the card pass, a card is marked `chosen_by: model`: a model kept, of up to eight rows found
  by words, only those that answer the decision point (each with its one-line `paraphrase`), and
  a point none answered has no card. `topic-cards` passes both on (`chosen_by: words` for the
  other cards); the author and the checker still read and cite each row by its `text` (rule 16).
  Cards built before read as before. The rows the model is shown are found over more of each
  row (its abbreviations written out, the table's sub-heading) and include rows that hold one of
  the point's words (#339), so fewer cards are emptied for want of the row that answers them;
  until a pair is asked again with them, its card is the one the earlier answer made.
- **Rows for a guideline no rule reads** (#282). A library's build now takes a model's answer
  kept as `_rows/<file's name>.ai.jsonl` as the rows of a document that none of the row readers
  reads (a publisher's own layout or grades): `read_by` `ai`, unconfirmed, with the strength and
  the certainty as the guideline prints them. The brief and how to run it are in
  `docs/guideline-ai-pass.md`; nothing changes for a library without such answers.
- **A library's rows say what their abbreviations stand for** (#324). Where your own library's
  build wrote them, a recommendation row now comes with `expanded` (its wording with each
  abbreviation written out, from the guideline's own legend or list first), `context` (the
  sub-heading of an ESC table the row stands under: the patients it is for) and `unexplained`
  (abbreviations nobody could write out). `evidence-match` and `topic-cards` pass them on; the
  author and the checker read a row by them and still check `text` against its page. Rows,
  ids and confirmations are unchanged, and an index built before reads as before.
- **US guidelines beside the European ones** (#281). 69 decision points of the default
  blueprint also cite one of the 11 US guidelines the owner kept: `ACC/AHA ACS 2025`,
  `AHA/ACC hypertension 2025`, `ACC/AHA/ACCP/HRS AF 2023`, `AHA/ASA AIS 2026`,
  `ATS/IDSA CAP 2019`, `ATS CAP 2025`, `ASH VTE treatment 2020`, `ACG UGIB 2021`,
  `AASLD ascites 2021`, `ACG HE 2026` and `ACG cirrhosis preventive care 2026`, each after the
  European tag, with its central check record and its place in the evidence sources.
- **Preparing the next round runs on `turn`** (#143). After the close, and in a prepare-only
  session or the nightly task, Claude now prepares the next round with `cme.py turn --prepare`,
  one step per call, as a round runs: the engine says which helper to start (author, checkers,
  tag checkers), when the round goes back once for a revision, and what to publish, so the
  recipe left `preparing.md` and `prepare_only.md`. Nothing changes for you, the ledger or the
  page; the nightly task's prompt stays as it is, and the older commands (`prepare`,
  `finish-prepare`, `tag-checks`) work as before.
- **A recommendation table read as text** (#313). When a guideline page gives a row's wording
  but not its class and level (the table's columns are lost in the text), the checker confirms
  the wording from the page and looks up only the class and level on the web; it never confirms
  a class or level it did not see.
- For maintainers: the rows of a library read cleaner after the quality gate of #270 (93 of
  100 right, class and level in all 100; #321). A row only the rule read is left out where a
  model read the guideline; a row cut at its start takes the model's wording or is left out;
  a sentence quoting another guideline's recommendation is no row; a statement goes on across
  a column break; comparison signs a PDF's font garbled are put right; a table's abbreviations
  and status labels no longer run into a row.
- For maintainers: a recommendation that ends "using the following doses:" is read with its
  dose table (#323; found in the owner's review of 20 rows); the library's summary lists the
  documents with rows that stop at a colon (`rows_open_ended`).
- For maintainers: the follow-ups of the second sample (#321, #323). The at-least sign of the
  Journal of Hepatology's font is put right in nine more EASL guidelines, and an IAP 2025 dash
  between figures; a statement whose words that sign put out of order is left out; a NICE page
  number no longer runs into a row; a row the rule cut at its end, or read with a table's
  sub-heading before it, takes the model's wording; the last two rows that stopped at a colon
  are read with their lists.

## What is new in version 8.11.0

- **Card suggestions are answered a round sooner.** A suggestion made on a card in the deck is
  read at your next save; the rewritten card (or the reason it was not changed) now reaches the
  deck as soon as the next round is prepared, right after that round's reflection, instead of
  waiting until the prepared round is played. Claude also tells you at the save that your
  suggestions are with the author. No change to the ledger's format or the deck page.
- **More podcast shows in the episode index** (#287). 111 of the 121 listed shows are read
  (102 before), the Substack shows among them; six whose feeds cannot be read are kept apart
  with the reason (`episode_shows_extra.json`).

## What is new in version 8.10.0

The evidence ladder in a round (#245, steps 3–7): topic cards, rows read once, and a log of
what settled each claim.

- **The check ladder** (#273). With a library, a round brings in only its topic cards and
  confirmed rows at the start, and the full database only when a claim misses them.
  `evidence-match` lists the `misses` and prints the command that brings the database in. Each
  claim in an evidence file says which step settled it (confirmed row, card, row, passage,
  web); `finish-prepare` counts them. A measured round settled 11 claims with 12 web lookups,
  against 35 without a library (#260).
- **The author writes from the topic card; the checker confirms its rows** (#272). With your
  library's topic cards, the author is given the rows matched to each item's decision points
  (`topic-cards`, kept in the work folder as `topic_cards.json`, never in the store) and writes
  from a row only when it governs the decision, citing it. The checker looks each cited row up
  (`evidence-match --row`) and reads it against its page until it is confirmed; a citation alone
  settles nothing (rule 16).
- **A row confirmed once is not read again** (#267). `evidence-confirm` records a row read
  against its page in `confirmed.jsonl` beside the library; `evidence-match` gives every row a
  `status` (confirmed, unconfirmed, or stale when its document was replaced or the claim cites a
  newer edition).
- **`turn` shows the `library` setting** (#273): a round run through `turn` now knows the
  learner has a library.
- For maintainers: topic cards for each blueprint decision point and the guideline it cites,
  built with the library (`cards.jsonl`, #271); a model's reading of ESC recommendation tables
  merged with the rule's (`docs/esc-ai-pass.md`, #268), run for the 16 ESC guidelines among the
  40 most cited (#269: 4,048 rows across the 38 of the 40 in the owner's library); `read` lists
  a table's continuation pages (#307); the tester export of rows and cards as paraphrases,
  without the guidelines' wording (`evidence_export.py`, `docs/tester-export.md`, #275).

## What is new in version 8.9.0

Recommendations as rows (#245, steps 1–2 of the evidence ladder), and some old code gone.

- **A claim gets the recommendation itself first** (#266). When your library's index holds a
  guideline's recommendations as rows, `evidence-match` gives the matching row (number, page,
  wording, strength, class and level where the guideline has them) before any passage, for a
  claim that cites that guideline. The library's builder reads the rows by rule, one parser per
  guideline family: NICE numbered recommendations (#262), BTS graded statements (#263),
  statements with a strength marker such as KDIGO's (1B), GRADE in words, EASL/Baveno and ESMO
  grades (#264), and ESC class and level tables (#265). On the owner's 288-document library:
  about 10,000 rows from 138 documents. Rows hold guideline text, so like the library they stay
  in the learner's private place and are never published.
- **Ledgers saved before 7.0 are no longer read** (#135). Every command refuses them in one
  line and writes nothing; saving once with 7.0–8.8 brings an old ledger up to date. Moving a
  ledger with history onto a new blueprint is a maintainer's step now (`maintain.py
  apply-mapping`), not part of a round.
- **Pulmonary embolism** decision points cite the 2026 AHA/ACC multisociety guideline beside
  ESC PE 2019 (#279).
- Docs: the glossary and the evidence check no longer say Economy has no podcast picks; they
  stay since 8.5.1 (#286).
- For maintainers: the open evidence index pins 91 more sources to their DOI and fixes 14 wrong
  matches (#284); the baseline rounds that measure the evidence check with and without a
  library are in `docs/usage-measurement.md` (#260, #261); the simulation's cards check accepts
  statement card keys (#294); a test checks the four podcast episodes of #193 are found.

## Flashcard deck 1.3.1

- A screenshot you have just added under **Figures to add** now shows on the card's back at
  once, in the same visit; before, it showed only from your next visit (#192). Existing decks
  pick this up at the next close.

## What is new in version 8.8.0

- **Where your library is, is remembered** (#245). Say once "my library is in `owner/repo`"
  (or a folder): it is kept as `profile.library`, `start` gives it to the assistant, and every
  round and every preparation brings the library's index in by itself. "Forget my library"
  clears it. The prepared round stands either way.

## What is new in version 8.7.0

The library as a database, and a lookup that reads less (#247; the first step of #245). Tested
on ten of a learner's own guideline PDFs: the passage that answers came first for ten of ten
claims, and the lookup's output was about half the size.

- **`library.db`.** The library's builder (`evidence_index.py library`) now also writes the
  passages as a SQLite database with a full-text index. `evidence-match` asks it when it is in
  the work folder (as it is, or gzip-compressed) and this Python's sqlite3 can; otherwise it
  reads `library.jsonl.gz` as before, with the same answer in the same form.
- **A rarer keyword counts for more.** Passages are ranked by the keywords they hold, each
  weighing more the fewer passages hold it, so an abbreviation list no longer outranks the
  passage that discusses the drug.
- **When the guideline the claim cites answers, only it does.** No third passage from another
  document.
- **A passage is given as the part round the keywords** (about 700 characters, preferring the
  place that words a recommendation); `--full` gives the whole passage.
- **The builder**: reference lists are not indexed; a numbered sentence ("53. For adults with
  septic shock we recommend …") is no longer taken for a heading; a file kept twice under two
  tags is indexed once and found by either; a file that reads as an erratum or a summary, or a
  guideline tag on a few pages, is listed for the learner to check.

## What is new in version 8.6.0

Evidence beforehand (#243): the checker asks an index before the web. As with the podcast
picks of 8.5.0, source text that can be prepared outside the round is no longer looked up
during it.

- **New command `evidence-match`.** It finds, in the evidence indexes of the work folder, the
  passages that hold a claim's keywords: up to three a claim, the most keywords first, then the
  document carrying the guideline tag the claim cites, then the learner's own library, then the
  newer document. A claim whose recommendation or figure is in a passage is settled from it;
  only the rest is searched for on the web (`evidence_check.md` §0).
- **A library of your own.** A learner may keep the guidelines and papers they downloaded
  themselves in a private repository or folder; a script in the source repository
  (`evidence_index.py library`, `docs/personal-library.md`) cuts them into passages by page and
  section. The assistant copies that index into the round's work folder
  (`evidence_library.md`). It stays there: it is never published, and feedback and cards
  paraphrase and cite as for any source.
- **The open-text index.** The repository's weekly job builds an index of sources whose licence
  permits redistribution (CC0, CC BY, CC BY-SA), asked of Europe PMC per source, and publishes
  it on the `evidence-index` branch; the checker downloads it. The list of sources
  (`evidence_sources.json`) starts empty: it is filled as guideline tags are resolved to
  identifiers. A source under any other licence is listed without its text.
- No guideline text ships with the plugin, and none is distributed unless its licence permits.

## What is new in version 8.5.1

- **Economy keeps the podcast picks.** They come from the episode index since 8.5.0 and cost
  no search, so the Economy preset no longer turns them off. A learner on Economy gets the
  Listening section from the next round; one who turned the picks off themselves keeps them
  off.

## Page update 5.11.1

- The Economy option no longer says "no podcast picks".

## What is new in version 8.5.0

Podcast picks from an episode index (#238). The Listening section no longer searches the web
for episodes after a round, and no longer depends on reaching an episode's Spotify page. Every
episode of the listed shows (about a hundred, some 14,000 episodes) is kept in one file that is
rebuilt weekly outside the round; after grading, the assistant downloads it and the engine finds
the round's episodes in it by keywords, in under a second.

Listening:
- **Up to three episodes a round, one per item**, for the learner's biggest problems first: a
  confident error, then the lowest score, then the case before a question (the engine's rule).
  Before: up to two per topic, chosen from candidates a checker had searched for.
- **A ladder of keywords.** For each item the examiner names the gap the learner showed in a few
  keywords; the kit already holds the topic's keywords (`names:`) and, new, the broader field's
  (`broad:`). The best match wins: the gap's words together with the topic's, then the topic's,
  then the field's; a title before a description; then the learner's trusted shows; then the
  newest. The section says when a pick is broader than the gap, or covers the topic as one
  segment of an episode. British and American spellings match each other.
- **Links that open a podcast app.** Each pick has a link for Apple Podcasts (when the episode
  is among the show's newest 200 there) and one that opens the episode in whichever podcast
  app the listener has (pod.link). Both come from the index and are copied by `save`, never
  retyped. Spotify links are no longer given; sessions of earlier versions keep theirs.
- **New command `listen-match`**; `feed-match` and the work folder's `feeds.json` are gone,
  as are the checkers' episode search and the lint's check of candidate episodes. A prepared
  round of an earlier version still runs: the candidate lines in its kits are passed over.
- **Without the index** (a shell that cannot download it), the engine reads a snapshot shipped
  with the skill, the newest episodes of each show by title (16 per show), and the section says so.
- **Thin coverage.** In the first round of a block whose field fewer than two listed shows
  cover, the section ends with one line asking the learner for shows they trust.
- **Maintainers**: `maintain.py episode-index` builds the index (run weekly by the
  `episode-index` workflow, published on the `episode-index` branch) and `episode-snapshot`
  cuts the shipped snapshot from it; `episode_shows_extra.json` lists shows that are indexed
  without being on the shipped list.

## Page update 5.11.0

- A podcast pick in "Reading, listening & figures" now shows its two links, "Apple Podcasts"
  and "Other apps"; a pick of an earlier session keeps its Spotify link.
- The Podcast picks switch describes the new section.

## What is new in version 8.4.0

Spacing presets (#200, ADR 0026). The default spacing is now **Wide** (strategy S6 of the
spacing report, #199): topics come back in three weeks to a year and a half, and about half of
each round covers new ground. New learners choose Wide, Balanced or Focused at setup (no answer:
Wide); an existing learner keeps every due date and, at the close of the first round after the
update, is told once in one line what their spacing now is and how to change it ("spacing
focused" or "spacing balanced" in a chat, or the new Spacing control on the page).

Spacing:
- **Three presets** (#200): Focused (S7, ladder 7 to 180 days), Balanced (S4, 14 to 365) and
  Wide (S6, 21 to 545, the default for new and existing learners). Each preset also turns on the
  8.3.0 switches: fact misses go to cards and open no gap (#196, #228), nearness (#198) and card
  pull-back of 14 days (#197). A ledger from before keeps its own ladder only if its learner
  changed it (the old default 1-3-7-16-35-90 reads as the preset's); a change of preset leaves
  dates already set as they are.
- **Exhausted themes** (#200): a case on a theme whose every topic is tested and still resting
  revisits the topic tested longest ago instead of asking for an untested one the theme no
  longer has.
- **Plans independent of the hash seed** (#182): the domain weights, and the ratings an amended
  round restores, follow the ledger's order instead of a set's, so the same ledger always gives
  the same plan. Plans of an existing ledger may shift once.

Cards and figures:
- **Card sources** (#132): a card's source is its tagged guideline where that guideline states
  the fact; otherwise another reputable source, marked openly `(not in <tag>)` on the source and
  on the deck's back. The checker checks the tagged guideline first, and `cme.py` checks the
  mark's form.
- **One figure per round with Economy, cards included** (#232): card figures share the Economy
  cap with feedback figures (a finding first; at `save` the feedback's figure before a gap
  card's). Full is unchanged.

Developer tools (not shipped):
- The simulation's blinding check lists two known false positives as to review instead of as
  leaks: a topic label that stands only as a component of a standard score named near it, and
  the case's own label inside the case's own presented text (#132).

No change to the ledger's format: the preset is a new setting (`config.spacing_preset`) that the
first save writes, so other devices need not update first.

## Page update 5.10.0

- A **Spacing** section ("How soon topics come back") to choose Wide, Balanced or Focused; the
  change applies from the next round, and the settings list shows the spacing (#200).

## What is new in version 8.3.0

Spacing, cards, figures and podcasts (#191, #192, #193). The new spacing switches are off (or
zero) by default: rounds are scheduled as in 8.2.0 until a default and presets are chosen from
the spacing strategies report (#199, #200).

Spacing:
- **One spacing policy** (#194): every spacing number (interval ladder, minimum return,
  drill-down limits, block length and shares, backlog) is read from the learner's settings
  through one policy, with today's values as defaults; no schedule changes.
- **Fact misses keep the topic's rung** (#196, `config.spacing.fact_misses_to_cards`, off by
  default): a topic whose misses are all facts (knowledge: missing, numeric, outdated) neither
  resets nor advances (with the decision wrong because of the fact, it returns after the step
  below's interval); the facts go to cards.
- **A fact-only miss opens no gap** (#228, same switch): on a topic whose misses are all facts,
  `save` drops the examiner's gap with a warning and releases the items' cards as gap cards,
  queued first; a transfer gap, the learner's own report and an open gap stay.
- **Fact-gap pass** (#205, same switch, flashcards on): once per ledger, `backfill --gaps` turns
  open gaps that are fact-only by their coding into statement cards and closes them
  (`closed_by: cards`); the next close lists them once, and the progress review counts them
  apart (`gaps_closed_by_cards`).
- **Nearness in spacing** (#198, `config.spacing.nearness_*`, all weights 0 by default): holds
  back a due or new topic tested lately itself (same disease) or whose near neighbours in the
  blueprint (same domain) were, and ranks a topic's sub-topics by how lately they and their
  siblings were tested.
- **Struggling cards pull their topic back** (#197, `config.spacing.card_pullback_days`, 0 by
  default): a struggling card brings its topic's due date that many days forward at the close
  (no sooner than the minimum return, once per struggle), counted as `deck.topics_pulled`.

Cards:
- **Statement cards** (#201, #202): a card may be a 2-3 sentence statement with 2-6 blanks under
  one key (`gentamicin/endocarditis`); the deck reviews each blank as a sibling with its own
  schedule, showing the statement with only that blank hidden and burying the others for the
  day. One-blank cards are unchanged. A statement is one Anki note and one CSV row (the blanks'
  schedules in a new `blanks` column, before `reviews`: a spreadsheet that reads an older export
  by column position needs the change); a changed source suspends and restarts all its blanks
  together; the lint points at a card whose key nests with a known fact.
- **Cards per round** (#203): a learner setting (16 by default, 8 with Economy, 1 to 100), set
  in setup, in a chat or under Extras on the page, replaces the fixed per-item card caps with a
  round budget spread over the items, gap cards first; the lint and `save` enforce it.
- **No pure-recall MCQs** (#204, rule 15): the fact becomes a card, the MCQ tests a decision or
  an interpretation, and the checker flags a breach.

Figures:
- **Figure link on visual cards** (#206): the author marks a card whose fact is seen with
  `visual:`; the checker adds a verified `figure:` link (or `none found`), shown on the card's
  back only. Card figures are not counted against the round's figure caps.
- **Figures to add** (#207, ADR 0025): the deck lists the cards with a suggested figure and no
  picture; paste or choose a screenshot (shrunk on the device to 1000 px JPEG, about 175 KB at
  most), kept in the deck's own database and shown on the card's back only, or mark it "doesn't
  fit" (reversible). Items still never carry images (ADR 0016).
- **Pictures go to Anki** (#208): the deck's Anki export carries a card's suggested figure on
  Back Extra; a deck with screenshots exports a ZIP (notes as HTML, pictures in
  `collection.media/`, a READ ME); the CSV gains a `figure` column. The close's Anki file carries
  the same figure line (never a picture).

Podcasts:
- **Podcast picks** (#209): episodes of 5 to 120 minutes (was 15 to 90), up to two picks per
  topic.
- **Search by name** (#210): each topic line of a kit's Listening section carries `names:` (the
  disease, organism or drug and its synonyms); the checker searches by those names, then within
  the trusted shows, then the failure points' wording, then the web.
- **Shows with feeds** (#211): a default list of 95 shows ships with the skill
  (`templates/podcast_shows.json`: name, area, Spotify show, RSS feed); a trusted show can carry
  its feed ("my shows"), and `start`/`prepare` write `feeds.json` (the learner's feeds first,
  then the shipped shows of each topic's areas, at most 16 a kit), matched by the new
  `cme.py feed-match`, which refuses a feed declaring XML entities.

Developer tools (not shipped):
- `sim/schedule_sim.py` plays spacing strategies over weekly rounds with a scripted learner, no
  LLM (#195); strategies S1-S8 of #191 are in `sim/strategies/`, with results, assumptions and a
  proposed default (S4, S6 as the alternative) and presets in
  `sim/reports/spacing-strategies-2026-12/` (#199).

No change to the ledger's format: the fact-gap pass's record (`fact_gap_pass`) is a new kind of
top-level record (`LEDGER_CARRIED`, ADR 0021) that an older engine carries through as it is.

## Page update 5.9.0

- Under Extras, a **Cards per round** field (1 to 100) beside the Flashcards switch (#203).
- The Podcast picks hint says up to two episodes per topic (#209).

## Flashcard deck 1.3.0: statements and figures

- **Statement cards**: each blank is reviewed on its own schedule, with the rest of the
  statement shown (#201, #202).
- **Figures**: a suggested figure link on the back of visual cards (#206), and a **Figures to
  add** list where you paste a screenshot for a card or mark it "doesn't fit" (#207).
- **Exports**: the CSV has one row per statement (new `blanks` and `figure` columns); the Anki
  export carries the figure, as a ZIP with your pictures when you have added any (#202, #208).
- Existing decks pick this up at the next close (the deck page is republished when its version
  is older).

## What is new in version 8.2.0

Ready to share with colleagues (spec #155).

- **A step-by-step install and first-run guide** in the plugin README, written for physicians who
  have never installed a plugin: the setting to turn on, both ways to install, the first round,
  the three most likely problems, and everything the plugin sends and fetches (#157, #163).
- **Plain messages when something is missing.** Without code execution, Python, the artifact tools
  or web search, Claude now says in two sentences or fewer exactly what to turn on, for example
  Settings → Capabilities → "Code execution and file creation" (#158).
- **A round that stopped can be picked up.** After a usage limit or a closed chat, say "my last
  round stopped" in a new chat: Claude says in one line where things stand. A saved round keeps
  everything; a prepared round that was not saved comes back with the same questions (#159).
- **A missed reflection is offered first.** If your last round was saved without its reflection,
  a new conversation offers it in one line before the next round; say "skip" to go straight on
  (#176).
- For maintainers: the engine is now the package `scripts/cme_engine/` (ADR 0024), its longest
  functions are broken into named steps, the repo is linted and formatted with ruff in CI, the
  plugin has its icon and licence in the manifest, and `docs/how-it-works.md` explains the method
  (#160, #161, #162, #164, #165). `scripts/cme.py` is still the command to run.
- No change to the ledger's format.

## What is new in version 8.1.0

- **The model you start the conversation in runs your round** (ADR 0023): it writes the questions
  and grades them. Before, Full asked for "the most capable model the session offers" for the
  author, so a round could be written on a model you had not chosen.
- **The source check has a set model: Opus with Full, Sonnet with Economy.** In a test on 30
  planted errors (subtle and obvious), no model passed a wrong fact as correct; Opus and Fable
  caught 29, Sonnet 22, the rest left unchecked rather than wrongly confirmed.
- **A warning before a round below your setting's model.** Full is meant for Claude Opus 5.5 or
  above, Economy for Claude Sonnet 5.5 or above. A round started below (Haiku, an older version,
  or Sonnet with Full) asks you first
  whether to go on or start again in a stronger model; nothing is saved until you say go on.
- No change to the ledger's format.

## Page update 5.8.2

- The Full and Economy descriptions under Settings say which model checks the sources and which
  conversation model each is meant for.

## Flashcard deck 1.2.0: Suggest

- **Suggest on every card.** Under the answer of each card in your deck there is now a
  **Suggest** link beside "This card is wrong": write a line of what you think belongs on that
  card (a maximum dose, the population it applies to, a caveat). The card stays in review. At
  your next round's close your suggestion goes into your record, and the round after that is
  prepared with it: the author checks it against the sources and, if it holds, rewrites the card
  with it (verified like any card) and lets it shape that round's new cards on the same topic.
  The rewrite replaces the card in your deck, restarted as new, which settles the suggestion.
  You can edit or withdraw a suggestion until then. If the author does not take it up (no
  source supports it, it belongs on a card of its own, or the check could not verify the
  rewrite), the author says why in one line, and the deck shows you that answer on the card the
  next time its answer comes up ("Not added: …"), once. A suggestion is handed to the author
  once; change it and it goes again. Your text is kept as a line of plain text and read as a
  suggestion to check, never as an instruction.
- **Cards reach the deck when the round is saved**, not at the close. A round whose
  reflection you skip no longer holds its cards back; the close sends only what is left
  (cards from an earlier round still owed, set-aside cards, answers to your suggestions). The
  Anki file still comes with the close.
- Existing decks pick this up at the next close (the deck page is republished when its version
  is older).

## What is new in version 8.0.0

Released 2026-11-30, from the architecture review of that day (#134, #136–#141 and #132). The
version goes to 8 because the way the assistant runs a round changed underneath, even though a
round looks the same to you.

For learners:
- **Rounds run the same, more reliably.** The assistant used to follow a long recipe for each
  step of a round (which command, in what order, which file to write when). That recipe now
  lives in the engine: at every step the assistant asks it where the round stands and what comes
  next, and keeps for itself only what needs judgement: presenting, marking your answers against
  the evidence, writing the feedback, and understanding what your message is. Fewer places for a
  step to be missed, and less for the assistant to read each round.
- **What you say is understood for what it is.** Each of your messages is taken as an answer, a
  remark for the log, your reflection, a disputed grade, a score you set ("record it as 4"), a
  topic you want to stop seeing ("I know this, stop bringing it back"), a request for a
  flashcard, or you ending the round ("I have to stop here"). "Stop bringing it back" never
  ends the round, and ending the round never stops a topic.
- **Ending a round early.** If you stop after answering the short questions, the round is graded,
  saved and closed on them; the case comes back in a later round ("set aside unread" if you
  never saw it, "left ungraded" if you had already read it). If you stop before answering
  anything, nothing is recorded and the questions come back.
- **A dispute gets its own reply**, settled against the source before the round goes on, and is
  kept in your log in order.
- **Your Anki file comes with the close.** Each round's flashcards are attached as an Anki file
  to the closing message, so you never have to look for it (on the page store the cards go to
  your CME Flashcards deck as well).
- **Updating no longer locks your other devices.** Your ledger now carries a format number:
  a device on an older release keeps working as long as the format is the same, and is asked
  to update only when a release really changes the ledger. One last time: **a device still on
  7.2 or older must be updated once** before it can save rounds written by 8.0.
- **Flashcard deck 1.1.0.** The deck's Anki export now starts with the same lines as the close's
  Anki file, and the deck page is republished only when the skill has a newer one.
- Feedback checks that a reason you give is about this patient, not another question's.

Technical (each with its issue):

- **SKILL.md around `turn`** (#141, ADR 0020). The round section is now judgement plus `next`:
  starting a round (`turn --store`, which takes `start`'s one-off options too), labelling and
  filing each learner message first (`turn --label`), what the assistant judges (presenting,
  marking, the live feedback, the reflection, the close) and publishing; the five-turn recipe is
  gone and the reading table keeps for rounds only the triggers the learner's words set off
  (dispute, set score, stop, card request); the rest come from `next.read`. SKILL.md 260 → 236
  lines. References that described the old command sequence (`grading.md`, `unprepared.md`,
  `requests.md`, `publishing.md`, `deck.md`, `session_log.md`, `listening.md`, `store.md`,
  `prepare_only.md`, `preparing.md`) and the simulation's examiner prompt now point at `turn`.
  The line for a round the learner ended says "set aside unread" only when the case never went
  out; a case the learner had seen is "left ungraded" (`set_aside_line`). The older commands all
  still work, and a round begun with them carries on under `turn`.
- **`turn` takes every kind of message, and rounds already under way** (#140, ADR 0020). A
  learner's message can now be labelled `end-round`, `dispute`, `set-score`, `topic-stop` or
  `card-request` as well as `answer`, `notes` and `reflection`; each phase takes the labels that
  make sense there and refuses the others in one line that says why and which it takes. Ending the
  round ("I have to stop here") goes in as notes, never as an answer: with the short questions
  answered the round is graded, saved and closed on them, the case set aside to come back in
  a later round (`draft` gives the final draft without anything of the case, only its closing parts
  when the questions' feedback went out already); with nothing answered nothing is recorded and the
  next round can start. "I know this, stop bringing it back" is a `topic-stop`, never the end of the
  round: like a score the learner sets or a gap they close (`set-score`) it is done without arguing
  and goes into the reflection form, which the reflection's turn reminds of. A dispute is taken once
  a grade has gone out, points to `disputes.md`, and its reply goes out alone and is filed after it
  (no step is taken until it is). A card request gets "Noted: I'll make that card once the round is
  graded" until an item is graded, then is written, checked as `request-card` checks it, and sent to
  its checker. A round begun with the older commands carries on under `turn`: the first message
  counts as out once `sent` stamped it (its stamp now says `by: sent`) or the learner answered it,
  so running `cme.py sent` by hand no longer makes a later `turn --sent` look like the first
  message.
- **`turn` runs rounds with a case** (#139, ADR 0020). The one-call-per-step `cme.py turn` now
  takes every round shape: the short questions then a one-step or an unfolding case, the case
  alone, and case first. It sends the questions' feedback with the case and files the feedback
  alone as sent; after Stage 1 it gives the results bank and its "Add if not ordered" tests for
  Stage 2 (never a key) and files Stage 2 as sent; and it opens the case only once its last answer
  is in. Before then nothing it prints names the case's files, except a helper's brief. Two fixes
  on the way: the questions' draft no longer reads the case's kit or evidence file while the case
  is still to come, and a round prepared ahead with case first now starts with the case. A case
  first round written at the session gets its questions' kit from the questions' author
  (`author.md` §2), and a part graded without its kit says so at marking.
- **A new release no longer locks your other devices** (#136, ADR 0021). The ledger now carries a
  format number (`ledger_format`, 1) beside the release stamp. An engine refuses to write only a
  ledger of a newer *format* than its own ("update the plugin to continue", with nothing written
  and a round's files kept, as before); a ledger saved by a newer release of the same format is
  saved as usual. Reading is never refused. The release stamp stays, as information only. The
  format goes up only when a release adds something an older engine would leave wrong (a new
  ledger field, an upgrade step, a change to the card shape); a snapshot test enforces it.
  Ledgers without a format read as format 0 and are written as 1. Devices still on 7.2 or older
  know only the release stamp, so they need one last update after this release.
- **The maintainer's tools left the shipped engine** (#134, ADR 0019). `key-table`,
  `command-table`, `file-table`, `blueprint-md` and `central-checks` are now `maintain.py` at the
  root of the repo, with the same options and output; `cme.py` no longer offers them and only
  reads the central guideline records. Nothing changes for learners: every command a round, a
  setup or a review uses is where it was. `cme.py` opens with a module map, and each command's
  handler sits in its section.
- **Flashcard deck 1.1.0: deck guards (#137).** The deck page's Anki export takes its header
  from the engine (`ANKI_HEADER` in `cme.py`, filled into the page when the close writes it), so
  the exported file and the close's Anki file start with the same lines; the template as it
  stands offers no Anki export. The deck's summary now carries the page's version, and the close
  republishes the deck page only when the skill's is newer (a deck never opened, or one from
  before 1.1.0, gets it once; so does a deck still showing the template it was made from, which
  reports no version); a deck already current gets only its new card files. A test
  checks the engine's fallback of 15 new cards a day against the deck page's defaults.
- **`turn`, one engine call per step of a round** (#138, ADR 0020). The round's logic starts to move
  out of the five-turn recipe into the engine: `cme.py turn` reads where the round stands from the
  work folder, files the learner's message (labelled answer, notes or reflection) or the text just
  sent (the log's copy and the round's clock come from it), runs the existing commands as its own
  steps and prints one `next`: what to read, what to send, which form to mark, what to fix, which
  helpers to start and what to publish. This first slice ran a round of short questions only.
- **The Anki file reaches the learner at the close** (#132). The round's Anki file is written in
  the work folder, which the learner cannot open; `close` now prints its delivery step
  (`cards.deliver`: the file to attach, to the close message), and on a page store the deck comes
  first with the file attached as well. `turn`'s `next` at the close lists the file under
  `attach` (beside `send`: it goes with the message, not to the store) and its `send` says to attach it; a close run again after it was sent attaches
  nothing twice.
- **Feedback checks that a reason is this patient's** (#132). Before crediting a reason the
  learner gives, the examiner checks it comes from this item's patient, not another item's
  (`feedback_guide.md` §2).

## Page update 5.8.1

- **Done marks in Reading, listening & figures now follow you across devices.** They were kept
  in each browser's own storage, so a mark made on the phone did not show on the computer. They
  are now kept in the page's own database (`cme/library-done`, beside `cme/prefs`), never in
  the store; the browser keeps a copy, shown at once and used when the database cannot be
  reached. Marks a browser already held are added to the database the first time it opens
  the updated page, and returning to the page shows marks made elsewhere since.

## Page update 5.8.0

- The library section is **Reading, listening & figures**: figure links (viewed / not viewed)
  and the round's **Under the hood** note (done / not done) sit beside reading and listening.
- A **Review cards (~N due as of <date>)** button opens the flashcard deck (shown only for a
  web link); Progress gains **Your flashcards** (due, struggling, recall by tested topic), a
  snapshot as of the last save that names no coming topic.
- Settings gains **Extras**: flashcards, podcast picks, Under the hood and basis questions on or
  off (a switch you set is yours; the rest follow Full / Economy).

## What is new in version 7.2

Built on 2026-11-28/29 from the flashcards and Under the hood design (#100, ADR 0017) and #95.

For learners:
- **Flashcards (#102–#110).** Each round's author writes cloze cards for the facts its items turn
  on (doses, rates, thresholds, organisms), the checker verifies every one against your region's
  sources, and they are released only when their item is graded. They go to a new **CME
  Flashcards** page (deck 1.0.0: FSRS scheduling, 90% target retention, 15 new a day, retire,
  tag filter and cram, CSV/Anki export, settings), linked from your page and usable on a phone;
  a folder store gets an Anki file. No duplicate cards across rounds; a card whose source
  changes, or that you flag as wrong, is set aside and rewritten; cards you keep failing become
  gaps tested in a later round. Ask "make a card for …" in any round, and run a one-off backfill
  of cards from past rounds.
- **Under the hood (#111).** One short note per round on the mechanism behind a decision the
  round tested (how a test is measured, how a dose was derived), shown at the end of the
  feedback; never cards.
- **Basis questions (#112).** About one round in five, unannounced, one focused question asks the
  basis of a decision inside a clinical setting; a miss is a gap on the clinical topic.
- **Figures (#95).** Visual findings that decide an item or a rubric row get links to real
  figures (Radiopaedia, LITFL, DermNet, open-access reports), verified by the checker; links
  only, never images in the items.
- **Switches (#113).** Flashcards (Economy: smaller caps), podcast picks (off in Economy), Under
  the hood, basis questions and figures can each be turned on or off.

Technical: ADRs 0016 (figures are links only), 0017 (flashcards and Under the hood), 0018 (cards
reach the deck as files); rule 13 `standards_cards.md`, rule 14 basis questions; checker card
verdicts (`evidence_check.md` §8); ledger `card_facts`, `deck`, `cards.cites`,
`card_backfill`; commands `request-card`, `backfill`, `finish-backfill`, `close --deck`;
`templates/deck.html`; testing mode asks about each round's cards; simulation checks caps,
verified sources, unique fact keys and agreement with the key (#114).

## Page update 5.7.1

- Security: session text and progress reviews are shown as Markdown only. HTML inside them is
  shown as text, links open only web (http/https) or mail addresses, and images show their
  description instead of loading from elsewhere. The Markdown library is carried in the page
  rather than loaded from an outside server. Nothing else changes.

## Page update 5.7.0

- Settings has a **Full / Economy** control ("How much of your Claude usage rounds use"), saved
  to `cme/prefs` as `usage` and applied from the next round; the settings list shows the usage.
- With Economy's own round the mix reads "… + 1 case every other round"; a mix saved on the page
  is the learner's own and has the case in every round.

## What is new in version 7.1

For learners:
- **Full or Economy.** Setup asks how much of your Claude usage rounds should take; switch any
  time by asking or on your page (page 5.7.0). Economy: questions written by the examiner's own
  model, only the facts the keys turn on checked, no podcast picks or deeper evidence, and a
  smaller round with the full case every other round. Your own settings always win.
- **No warm-up for new learners.** Guideline citations of the default blueprint are checked once,
  centrally, and ship with updates; your install no longer sweeps them. Any region reads the
  shared checks (UK and Europe the European set, everyone else the International set).
- **Lighter rounds.** The instructions are split so each step reads only what it needs: about 35%
  less reading per round.

Technical: `config.usage` preset applied at read time with `config.set_by_learner` (ADR 0015);
`start --case`; central records in `templates/guideline_checks.json` kept by `cme.py
central-checks` and `docs/maintaining-guidelines.md`, `config.guideline_sweeps` (ADR 0013);
references split (ADR 0014, `docs/reading-load.md`); simulation records tokens per role (#94);
measurements in `docs/usage-measurement.md`.

## What is new in version 7.0

Built on 2026-11-27 from the queue after 6.0 (#83 step 2, #84, #85, #89, #90, #56, #57, #72;
ADRs 0010–0012).

- **Installable anywhere (#56).** The skill ships as a plugin of its own. A new learner who skips
  the region question gets **International** guidance (European and US societies; an item never
  turns on a point where they disagree, and the feedback names both). Existing learners keep
  their region; a ledger from 6.0 or earlier without one keeps Iceland/Europe.
- **Guidelines kept current (#90, #89).** Each guideline the blueprint cites is re-checked while
  the next round is prepared (the round's own tags, plus a rolling sweep, plus a full sweep
  before a progress review); a superseded one is flagged, never silently rewritten. The
  remaining blueprint citations were checked; heart failure follows ESC 2026.
- **Your date, not the server's (#84).** A round is dated in the learner's own day; unattended
  jobs remember the learner's UTC offset.
- **Saving across devices (#57).** The engine finds the store's files by their content, writes a
  folder store itself after checking no other device wrote in between, and replays the job's
  steps on top of a newer ledger instead of failing.

Technical:

- New store file `data/guidelines.json` (one check record per tag; the ledger keeps only
  `guidelines_gen`), written before the ledger in the publish set (ADR 0011).
- New in the assistant's procedure: `--today` (the learner's date, fixed per job) and
  `--utc-offset` on `start`/`open`; `cme.py publish` (folder adapter); `open --reread` and step
  tokens in the ledger for rebase (ADR 0010).
- One load step for the ledger: declared shape, defaults applied once, named upgrades
  (`old_default_region`), tests per era (#83 step 2). One commit step for writing commands;
  `plan_round` split into eligible, slotted, briefed (#85).
- Tests run in parallel (`pytest -n auto`, #72); one version source checked by
  `tests/test_version.py`; MIT engine, CC BY-NC 4.0 content.

## Page update 5.6.0

- The page carries its content licence (CC BY-NC 4.0) in a comment; nothing visible changes.

## What is new in version 6.0

Built overnight on 2026-11-27 from the queue in issue #87, before the learner's test week
(issues #73–#83, #86, #88; ADR 0009).

- **Two-level blueprint (#81, #82).** The default blueprint is now 16 areas, 144 diseases and
  347 sub-topics, on the ABIM Internal Medicine skeleton with European guidance, each sub-topic
  with its decision points and aspect weights. The disease returns on schedule; the sub-topic
  rotates and is recorded; gaps retest the exact point; feedback links sibling sub-topics. An
  area's weight is its share of new material whatever its number of diseases. Existing ledgers
  keep their own blueprint; `settings --blueprint` and `apply-mapping` move one across.
- **Feedback from prepared, checked text (#78, #77, ADR 0009).** Kits hold finished feedback per
  rubric element (hit, partial, missed); the examiner marks first, then `cme.py draft` assembles
  the feedback, adapted live to the learner's words. One examiner brief (`feedback_guide.md`).
- **Grading and reflection forms (#76).** The engine prints them, rubric included; the command
  and file tables in `state_schema.md` are generated.
- **Evidence depth (#86).** The more often a topic is answered well in a row, the further behind
  the recommendation its feedback goes (guidance → studies → design → frontier).
- **The learner's stop and position note (#75).** "I know this, stop bringing it back" pauses a
  topic for 90 days (never for good); a position note on one decision point is respected, never
  marked down, and reviewed at each progress review.
- **One way to apply a round again (#74).** Save again, close, override and undo all go through
  one path; only the latest round on a topic is re-applied.
- **Scheduling (#79, #80).** With six or more topics overdue, repeats take 40% (theme 45%); a
  theme topic seen twice in a block waits a week. The theme proposal counts measured weakness;
  any area can be a theme; TOX and EMRG are one area.
- **Engine version on the ledger (#83, step 1).** An older engine will not overwrite a ledger
  saved by a newer one.
- **Tests run in-process (#73):** the suite takes about 40 s instead of 5 minutes.

## Page update 5.5.0

- "Your positions": the position notes in force.
- Tested sub-topics listed under their disease.

## What is new in version 5.0

Built from four real rounds in testing mode and an architecture review (issues #41–#57 on
GitHub; the plan, since removed from the repo, is [in its history](https://github.com/eliaseythorsson/clinical-cme/blob/608b5f4e384258273a41cdb5c8aea2dc6291c22b/docs/archive/plan-v5.md)).

- **Themed blocks.** Rounds run in blocks of 12 on one domain (two rounds per topic for a domain
  of fewer than four; 60% theme, 25% due repeats, 15% wildcard; 45/40/15 while six or more topics are overdue; the case on the theme), with a
  capped drill-down (a theme topic missed on its second round of a block waits a week) and a
  three-day rest after a miss. The theme is shown; topics stay blind.
- **Your level and aim in your own words.** Setup asks where you are and where you're aiming
  as two open questions; items are pitched to your paragraphs, editable on your page.
- **One work folder per job.** Every command takes only the work folder; one publish set says
  what to write back to the store, the ledger last.
- **A rulebook** (`references/standards.md`) for writing items, with a lint at preparation:
  one time anchor per case, crux tests requested not given, abbreviations defined once with a
  glossary line in feedback, results not ordered taught as such, no internal jargon.
- **Evidence checked at preparation** by fallback routes, counted, with one retry.
- **Podcast picks** prepared ahead (three Spotify candidates per topic), chosen for your actual
  gap after grading; **reading and listening** collected on a new page tab.
- **The page reads its own file** (`data/page.json`), already blinded; new estimates (5 min per
  MCQ, 10 per focused question, 25 per case) blending to your own pace; a time hint after five
  timed rounds.
- **Learner overrides** ("record it as 4", "close that gap") kept honestly beside the grading.
- **Faster start**: no reference reading before the first questions; the engine writes the
  opening line.
- Prepared rounds survive settings that don't change their content; the round mix set on the
  page wins over a prepared round.

## What is new in version 4.3.1

- A round keeps the date it was played on when the reflection arrives on a later day (before,
  its schedule shifted by the delay).
- Stage 2 of a case is assembled from the results bank alone; the examiner no longer opens the
  case's key before the final answers.
- Testing mode ("testing mode on"): a 30-second check at the end of each round and an automatic
  check that everything was saved, kept in `data/testing/`.

## What is new in version 4.3

The aim of this version: the learner is always reading, answering or reading feedback, never
waiting for something to be generated.

- **New order.** Short questions → their feedback → the full case → its feedback, with the gap
  summary for the whole round and one reflection at the end. The round is blind part by part,
  and the log keeps both feedback messages in place (`feedback_questions.md` and `feedback.md`).
- **The whole round is prepared ahead.** After each close the next round is planned and
  written in full — short questions, the case's Stage 1 with a results bank (so Stage 2 goes
  out the moment Stage 1 is answered), and the notes for both feedbacks — and kept, packed, in
  the store (`data/prepared.json`; `cme.py prepare`, `finish-prepare`), together with the checked
  evidence for it, so a key that current guidance contradicts is corrected before the round
  is ever played. The next session reads the store and presents (`start` finds it in the store copy,
  `present`); nothing is written or looked up before the learner starts, before the case
  appears, or before either feedback. An optional nightly scheduled task (`prepare_task`;
  `references/prepare_only.md`) prepares a round whenever none is ready. A prepared round is used only if the ledger and the mix are
  unchanged (`state_schema.md` §8).
- **Three roles, three models (the `helpers` setting, on by default).** Where the app has
  helper agents: an **author** on the most capable model writes the round
  (`references/author.md`); the conversation is the **examiner**, which grades against the
  evidence and never marks items it wrote, or even reads their keys before the answers are in;
  a **checker** on a mid-tier model verifies the sources when the round is prepared
  (`references/evidence_check.md`). Mechanical steps stay with the conversation. `helpers:
  false` makes one assistant do all three (`SKILL.md`, "Roles").
- **Behind the scenes at every step** the remaining work (filing for the log, the save, the
  next round) happens while the learner reads (`SKILL.md`, "Session flow"; `references/preparing.md`; `grading.md` §2).
- Leaner sealed drafts (one-line pre-flight record, keys before stems), so a round that could
  not be prepared still starts quickly.

## Page update 5.4.0

- **Reading & listening.** The further-reading pointers of a round's feedback are now also
  structured data: the examiner lists them in `round.json` as `reading` (topic, title, link,
  section, minutes, why), `save` writes them into the session document beside the `listening`
  picks, and the page file carries both as `library` (the last 100, newest first). The page
  has a "Reading & listening" tab that lists them by session and topic, with links that open
  in a new tab and a done mark kept in the viewer's own browser (never in the store).
  `cme.py` (`PAGE_VERSION = "5.4.0"`) upgrades older pages once, at the next save.

## Page update 5.3.0

- **Where you are, where you're aiming.** Setup asks two open questions and keeps the
  learner's paragraphs word for word (`profile.journey`, `profile.aim`); items are pitched to
  them and feedback written for them (`standards.md` rule 4: which decisions are tested, how
  much background or evidence depth, and an exam's own sources for an exam aim). A stage
  label and goal tags are derived for display only. The page's Settings tab shows both
  paragraphs with an Update box each (saved in `cme/prefs`, applied at the next round, which
  is then written afresh). Older ledgers fold `role`, `goals` and `notes` into the paragraphs
  unchanged. A new learner starts with one focused question and the case (about 35 minutes);
  MCQs are added on request.
  `cme.py` (`PAGE_VERSION = "5.3.0"`) upgrades older pages once, at the next save.

## Page update 5.2.0

- Real time per round. `cme.py` notes when each step of a round happens and records the
  round's active time, split into answering, waiting and reading, with idle stretches cut (no
  more 180-minute sessions when a chat is left open). Nobody types a time.
- Estimates move from the defaults to the learner's own pace over ten timed rounds; the page
  and the opening line then say "based on your last N rounds".
- From five timed rounds the close and the page show a hint: the median round against the
  budget, and the one change to the mix that would fit it best.

## Page update 5.1.0

- The page reads its own file. `cme.py` writes `data/page.json` with every ledger: exactly what
  the page may show (past sessions, topics already tested, the round mix with its time
  estimate, the block's theme, reviews, settings), already blinded and tested in Python. The
  page no longer reads the ledger, so it cannot show an open gap or a due date; `data/index.json`
  is gone (`cme.py rebuild-page` replaces `reindex`). A store from before this version gets
  its page file at the next save.
- Time estimates come from the engine and are realistic: about 5 minutes per MCQ, 10 per
  focused question, 25 for a case with its feedback (15 for a one-step case).
- Export is still a full backup; the page now says first that it includes the open gaps.
  `cme.py` (`PAGE_VERSION = "5.1.0"`) upgrades older pages once, at the next save.


## Page update 5.0.0

- The learner's page no longer previews the next round. The "Gaps & topics" view (open gaps by
  name, most urgent first, and every topic's next review date) and the "Due now" tile are gone.
  In their place a "Progress" view lists the topics already tested, most recently tested first,
  with mastery, last-tested date and calibration, and the summary band counts topics tested.
  Past sessions, scores, the score trend and progress reviews are unchanged. `cme.py`
  (`PAGE_VERSION = "5.0.0"`) upgrades older pages once, at the next save.

## Page update 4.2.1

- The learner's page was redesigned: a summary band with a score trend, a segmented view switch
  that actually switches views (the 4.2 page's panels used `display:flex`, which overrode the
  `hidden` attribute, so every tab stayed visible), readable session transcripts, gaps sorted by
  urgency with long notes folded, a topics table with mastery bars, and steppers for the round
  mix. `cme.py` upgraded older pages at the next save.

## What is new in version 4.2

- **Focused questions.** A short case that ends in one free-text question on a single decision
  (diagnosis, interpretation, the next test, management, disposition, prevention or prognosis),
  graded on the reasoning with a rubric written before the question is sent. They go with the
  MCQs, before the case; due topics and open gaps go to them before the MCQs, and the aspect
  asked rotates (`case_design.md` §11, `feedback_guide.md` §2 B2, `coding.md` §5).
- **Choose the round mix.** MCQs, focused questions and the full case can each be on or off, at
  setup, in a chat, or with switches in the page's Settings tab (stored by the page as `cme/prefs`
  and applied at the next round; the latest change wins).
- **The page updates itself.** A learner's page older than the skill's template is replaced in
  the normal save, once.
- Rounds without a case, stats that keep focused questions apart from the case, and a repair
  for gaps recorded on topics the ledger did not yet list.

## What is new in version 4.1

- **The ledger lives in files inside your own private "Clinical CME" page** (where the app can
  host one), so one read fetches it and one write saves the ledger, the session and the index
  together, refused rather than overwritten if another device saved in between. A folder or
  files you keep work as well.
- **Faster sessions, same quality.** Status and plan in one step; the case is drafted while you
  answer the MCQs; evidence checks run in parallel; the verbatim log is assembled from what was
  already written, and saves happen while you read the feedback.
