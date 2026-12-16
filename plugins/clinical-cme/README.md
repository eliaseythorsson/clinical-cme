# clinical-cme

Blinded clinical self-assessment rounds for physicians. Each round mixes single-best-answer
MCQs, focused questions (a short case ending in one free-text decision) and a full clinical
case, graded against current guidelines with cited sources, followed by a one-minute reflection
that decides when each topic comes back. Every round is saved in full to your own private page,
and a periodic progress review looks for patterns in your clinical reasoning.

Current version: **8.13.0**. Documentation: [skill README](skills/clinical-cme/README.md) ·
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

**A round.** The questions come blind: you are not told the topic until you have answered.
Short questions come first, each with its feedback as soon as you answer; then the case. Each
answer is graded against the guideline behind it, with the source cited. The round ends with a
one-minute reflection (how comfortable you felt, what feels shaky), which decides when each
topic comes back. A round takes about 20 to 35 minutes with its feedback, or the session length
you chose.

**Next time** just say **quiz me** in a new chat.

### Full or Economy

Rounds use your Claude usage, and a Pro plan has limits. You choose at setup and can switch at
any time ("use Economy", "use Full", or under Settings on your page). If you are unsure, choose
Economy: it is the safer choice on Pro.

| | Full | Economy |
|---|---|---|
| Usage | More | Noticeably less |
| Evidence checked | Every claim the feedback rests on | The facts the answer turns on |
| Podcast picks and deeper evidence | Yes | Off unless you ask for them |
| Default round | Your chosen mix (about 35 minutes) | 2 MCQs and a focused question; the full case every other round |
| Model to start the chat in | Claude Opus 5.5 or above | Claude Opus 5.5 or above |

Rounds run on the model you choose in the chat's model menu; if it is below the one in the
table, Claude checks with you before starting. Settings you choose yourself, such as your round
mix, always take precedence.

## 4. If something goes wrong

| What you see | What to do |
|---|---|
| Claude says it cannot run the plugin, or cannot create files | Turn on **Code execution and file creation** in **Settings → Capabilities** (step 1), then start a new chat. |
| You reached your usage limit in the middle of a round | Wait until your limit resets, then say **continue** in the same chat. If that chat cannot go on, start a new chat and say **my last round stopped**: Claude tells you in one line what was saved, and offers the reflection first if it was still to come. A round is saved just after its final feedback; one stopped before that starts again, and if it has the same questions, paste the answers you gave there. |
| Claude stops during or after a round and asks whether it may fetch a web page | Allow it. The plugin answers these requests itself for its own helpers (section 5); if you are asked all the same, the app you use does not run that part of the plugin. Preparing rounds overnight (say **prepare my rounds overnight**) keeps the work out of your chat. |
| On another computer or phone, Claude cannot find your page | Sign in to the same Claude account, then paste the link of your Clinical CME page into the chat (open the page and copy its address). |

## 5. What it sends and fetches

The plugin holds no personal data and sends nothing to its author. It uses only these:

- **Web search and page fetching**, to check the guidelines and studies the feedback cites
  against their sources, and that each figure it suggests is on the page it links to. The
  searches are about clinical topics, never about you.
- **No permission request for the listed source hosts.** When a helper of the plugin (the
  checker, or the author who writes from sources) fetches a page, a small program in the
  plugin, the fetch gate, answers the permission request in your place: a page on one of the
  listed hosts (regulators, medical societies, journal publishers, PubMed) is fetched without
  asking you; any other page is refused without asking you, and its claim is marked not
  verified. The list is `hooks/fetch_hosts.txt` in the plugin. The gate answers only for those
  helpers' page fetches: anything you fetch yourself, and every other tool, asks as before.
  Your own deny and ask rules still win; a host you allowed in your own settings is still
  refused for the helpers until it is in one of the plugin's two lists. To add a host of your
  own, write it on a line of a file named `fetch_hosts.txt` in the plugin's data folder (the
  folder under `~/.claude/plugins/data/` whose name starts with `clinical-cme`): the plain host
  name, such as `guidelines.example.org`, which covers that host and `www.` before it, nothing
  else. Add only a host that one body answers for; a line that names a whole registry
  (`co.uk`) or a place where anyone can publish is not read. The helpers themselves are refused
  when they try to write that file. A session in Claude's cloud starts with an empty data
  folder, so a host added there lasts for that session; tell the project about a host that
  should be on the list. In a Cowork session of the desktop app the gate does not act, and
  Claude asks as before.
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
  is kept. Nobody else sees it unless you share it.
- **Your own CME Flashcards page**, with flashcards on: a second private page in your account
  that holds your cards.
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
