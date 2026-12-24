# clinical-cme

Blinded clinical self-assessment rounds for physicians. Rounds are made of single-best-answer
MCQs, focused questions (a short case ending in one free-text decision) and full clinical
cases, graded against current guidelines with cited sources, followed by a one-minute reflection
that decides when each topic comes back. Every round is saved in full to your own private page,
and a periodic progress review looks for patterns in your clinical reasoning.

Current version: **8.16.0**. Documentation: [skill README](skills/clinical-cme/README.md) ·
[changelog](skills/clinical-cme/CHANGELOG.md).

This guide takes you from a Claude account to your first finished round. It needs no technical
knowledge; allow about ten minutes before the round itself.

## 1. Before you start

You need:

- **A paid Claude plan**: Pro or above.
- **A computer** with the Claude desktop app, or [claude.ai](https://claude.ai) in a web browser.
- **One setting turned on**, because the plugin runs a small program to keep your record:
  1. Click your initials or name in the lower left corner, then **Settings**. (Or go straight
     to [claude.ai/settings/capabilities](https://claude.ai/settings/capabilities) and skip
     to step 3.)
  2. Open **Capabilities**.
  3. Turn on **Code execution and file creation**. In the newer settings layout the same
     switch is called **Create and edit files**.

  On a Team or Enterprise plan, an Owner of your organization turns this on for everyone; ask
  them if you cannot find the switch.

## 2. Install

### From the Claude directory (once listed)

When clinical-cme is listed in Claude's plugin directory:

1. In the left sidebar, click **Customize**.
2. Open the **Plugins** tab.
3. Open the **Discover** tab.
4. Find **clinical-cme** and select it.
5. Click **Add** (some versions of the app say **Install**).

### Until then: add it from its source

This takes one extra step, and you only do it once:

1. In the left sidebar, click **Customize**.
2. Open the **Plugins** tab.
3. Click **Add**, then **Add marketplace**.
4. Choose **Add from a repository** if you are asked.
5. Type `eliaseythorsson/clinical-cme` and confirm.
6. Open the **Discover** tab, find **clinical-cme** and select it.
7. Click **Add** (or **Install**).

New versions arrive by themselves from the directory. If you added the plugin from its source,
turn on **Sync automatically** for the clinical-cme marketplace in **Customize → Plugins** (or
click **Check for updates** there now and then).

The plugin is saved to your Claude account, not to one computer, so it is there wherever you
sign in.

## 3. Your first round

1. Start a **new chat**.
2. Type **set up CME** and send it.

If Claude does not pick it up, type `/` in the message box, choose **clinical-cme** from the
list, and send **set up CME** again.

Setup takes about five minutes. Claude asks:

- in a few sentences, where you are in your training or career, and what you want the rounds
  to help you achieve (an exam, a level, areas to strengthen);
- whose guidelines to follow (International unless you name a country) and your specialty;
- how much of your Claude usage rounds should take, **Full** or **Economy** (below);
- what a round should contain, how long a session should be and how often you want one;
- how soon topics should come back: **Wide** (the default), **Balanced** or **Focused**;
- optional extras: flashcards, podcast picks, short "under the hood" notes.

Every answer has a sensible default, and everything can be changed later just by asking. Claude
then creates your private **Clinical CME** page, which holds your sessions, progress, reading
and settings, and offers the first round.

**Your claims bank.** The page also holds the medical facts behind your rounds, each with its
source. This bank is yours and private. It starts empty and grows with every round. Settings on the
page show how many facts it holds and how full it is. If it ever grows large, Claude tells you, and
can move it to a private GitHub repository of yours.

**Doses and signing.** Two helpers read each dose and threshold in its source, separately, and one
they agree on is used at once, in answers and on flashcards. No physician has checked it unless you
sign it. Signing is yours to do, and your responsibility: in the **Signing** view of your page you
read a fact against its source, then sign it, correct it or reject it. Doses and thresholds in use
stand first. Your rounds never wait for it. To do without the view, say **turn signing off**. If you
keep your record in a folder, there is no page to sign on.

**A round.** The questions come blind: you are not told the topic until you have answered.
Short questions come first, each with its feedback as soon as you answer; then the case. Each
answer is graded against the guideline behind it, with the source cited. The round ends with a
one-minute reflection (how comfortable you felt, what feels shaky), which decides when each
topic comes back. Unless you choose another mix, two kinds of round take turns: two focused
questions (about 20 minutes with feedback), then a full case on its own (about 25).

**Next time** just say **quiz me** in a new chat.

**Websites, once, after your first round (six or seven minutes, on a computer).** When your first
round closes, Claude offers one optional setup: 43 medical websites that a small program in the
plugin may open to check the facts in your feedback at their source. Say **set up my websites**,
then or at any time. You add them yourself under **Settings → Capabilities → Allowed websites**,
one at a time, as Claude shows them; then say **check my websites** and Claude names any you
missed. The setting lasts. You can skip it: rounds work without it, but more facts may be marked
"not verified".

### Full or Economy

Rounds use your Claude usage, and a Pro plan has limits. You choose at setup and can switch at
any time ("use Economy", "use Full", or under Settings on your page). If you are unsure, choose
Economy: it is the safer choice on Pro.

| | Full | Economy |
|---|---|---|
| Usage | More | Noticeably less |
| Evidence checked | Every claim the feedback rests on | The facts the answer turns on |
| Podcast picks | Yes | Yes |
| Deeper evidence, for a topic you already answer well | Yes | Off unless you ask for it |
| Default round | Two focused questions, then the full case alone, taking turns (about 20 and 25 minutes) | 2 MCQs and a focused question; the full case every other round |
| Model to start the chat in | Claude Opus 5.5 or above | Claude Opus 5.5 or above |

Rounds run on the model you choose in the chat's model menu; if it is below the one in the
table, Claude checks with you before starting. Settings you choose yourself, such as your round
mix, always take precedence.

## 4. If something goes wrong

| What you see | What to do |
|---|---|
| Claude says it cannot run the plugin, or cannot create files | Turn on **Code execution and file creation** in **Settings → Capabilities** (step 1), then start a new chat. |
| You reached your usage limit in the middle of a round | Wait until your limit resets, then say **continue** in the same chat. If that chat cannot go on, start a new chat and say **my last round stopped**: Claude tells you in one line what was saved, and offers the reflection first if it was still to come. A round is saved just after its final feedback; one stopped before that starts again, and if it has the same questions, paste the answers you gave there. |
| Claude stops during or after a round and asks whether it may fetch a web page | Allow it, or deny it: a page that is not read leaves its claim marked not verified. Then say **check my websites**: a site missing from your **Allowed websites** is named, and once you have added it the plugin's own program can read it (section 3). A link you give Claude yourself may still be asked about. |
| On another computer or phone, Claude cannot find your page | Sign in to the same Claude account, then paste the link of your Clinical CME page into the chat (open the page and copy its address). |

## 5. What it sends and fetches

The plugin holds no personal data and sends nothing about you to its author. It uses only these:

- **Web search and page fetching**, to check the guidelines and studies the feedback cites
  against their sources, and that each figure it suggests is on the page it links to. The
  searches are about clinical topics, never about you.
- **No permission request from the plugin's helpers.** The helpers (the checker, and the author
  who writes from sources) read a page with a small program in the plugin, never with Claude's
  own page-fetch tool, so they never stop to ask you about a website. The program asks only
  hosts on the plugin's list, `hooks/fetch_hosts.txt` (regulators, medical societies, journal
  publishers, PubMed), checks every redirect against the same list, and sends no cookies or
  sign-in; a host your account's **Allowed websites** do not let through is not read either
  (the setup in section 3 adds them). A page it cannot read leaves its claim marked not
  verified. The helpers cannot change that
  list. Claude reads the sources it checks in your chat itself the same way.
- **A copy of the messages while a round is open.** So that the log holds your answers and the
  feedback exactly as they were sent, the plugin keeps each message of that chat in a temporary
  folder where the chat runs, readable by you alone and sent nowhere, and deletes it when the round
  is closed. If you leave a round unfinished and go on writing in the same chat, those messages are
  kept there too, for up to six hours after the round's last step, and stay until a later round
  starts there; they are never put in the log. In a chat with no round open nothing is kept.
- **The open evidence index**: Claude downloads one file from this plugin's GitHub repository,
  passages of guidelines and papers whose licence permits sharing them, and looks a round's
  claims up in it on its own side before searching the web. Nothing about you or your round
  is sent.
- **A library of your own**, only if you set one up: Claude reads the index of documents you
  keep in a private place of yours, and does not pass it on (`docs/personal-library.md` in the
  repository).
- **The podcast episode list**, with podcast picks on: Claude downloads one file from this
  plugin's GitHub repository, the list of episodes of about a hundred medical podcasts, and
  looks your round's topics up in it on its own side. Nothing about you or your round is sent.
- **Your own Clinical CME page**, a private page in your own Claude account where your record
  and, with flashcards on, your cards are kept. Nobody else sees it unless you share it.
- **Your own claims bank**: the medical facts behind your rounds, each with its source, are kept on
  your Clinical CME page, or in a private GitHub repository of yours if you move them there. Nothing
  of it is sent to the author or to other users. Say **claims first off** to do without it.
- **The older shared claims bank**, only if you were invited to it earlier and have not named a bank of
  your own (nobody is invited any more):
  the medical facts behind your rounds and those read while grading, each with its source, what
  reading the bank's facts again found, and which of them a dispute of yours put in doubt (you
  were right, or both views hold), go to a page he reads. He sees that they came from you, never
  your answers, scores or profile.
- **Google Fonts**: your Clinical CME page loads its typefaces from Google's font service when
  you open it, as many websites do. Nothing from your record goes with that request.
- **Links in the feedback**: sources, reading, figures (for example on Radiopaedia) and, with
  podcast picks on, podcast episodes (Apple Podcasts, and pod.link, a page that opens the
  episode in your own podcast app). Claude opens the source and figure pages only to check them, as above; your
  own browser contacts those sites only when you open a link.

Reminders and preparing rounds overnight, if you ask for them, use scheduled tasks in your own
Claude account. If setup drafts an outline for a specialty the plugin does not yet cover, Claude
offers once to save it as a file you may send to the project; it holds nothing about you, and
nothing is sent unless you send it. A teaching case made from a past round, if you ask for one,
is a document or file in your own account. Never enter information that could identify a
patient.

## Claude Code

The plugin also runs in Claude Code, with your record in a folder you name (no page, no
overnight preparation):

```
/plugin marketplace add eliaseythorsson/clinical-cme
/plugin install clinical-cme@clinical-cme
```

It needs Python 3.8 or later. Other assistants and the API on its own are not supported.

## Licence

Content (instructions, references, templates, blueprints) CC BY-NC 4.0; the engine (the
Python scripts in `skills/clinical-cme/scripts/`) MIT. See [LICENSE.md](LICENSE.md).

Self-directed learning, not accredited CME. Content can contain errors; feedback cites its
sources so that every point can be checked.
