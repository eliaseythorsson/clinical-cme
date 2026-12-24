# The websites setup (issue #599, ADR 0038)

Read when the learner takes up the offer in the closing message of their first round
(`websites_offer`), when they ask at any time ("set up my websites", "check my websites", "which
websites do I need"), and when `open` or `start` prints `websites` (`state` `setup`: sites still
`missing`; `changed`: entries `added`): then one line, once in a conversation, between rounds or
after the first message's answer. A round never waits for it. Setup (`onboarding.md`) does not
offer it, and the offer is made once: never offer it again.

## 1. What to show (lightly adapted; for `changed` or `missing`, only those entries and §2)

> **Let Claude open the medical websites it checks against. Six or seven minutes, once.**
>
> While Claude checks the facts in your feedback, a small program in the plugin reads the source
> pages: PubMed and Europe PMC, medicines agencies and other public bodies, medical societies, and
> a few journals and reference works. Your Claude account decides which websites such a program
> may open, in a list called **Allowed websites**. The plugin cannot change that list, so you
> add the 44 entries by hand, one at a time, and the setting lasts, in every chat.
>
> **Where.** In a web browser on a computer, not the phone app:
> [claude.ai/settings/capabilities](https://claude.ai/settings/capabilities) (or your name in the
> lower left corner → **Settings** → **Capabilities**). **Use the internet while making files**
> must be on. Next to **Allowed websites**, choose **Manage**. Under **Add a website**, add the
> entries below exactly as written. Many sites are there twice, with and without "www": both are
> needed. Leave **Which sites to allow** as it is.
>
> **Not this one.** "Site permissions" (or "Allow all sites") is a different setting, for
> Claude's browser. It is not needed; leave it as it was.
>
> **What these sites see.** A request for a public page, or a search on a medical topic, from a
> program that gives the plugin's name. Nothing about you, your answers or your scores.
>
> **If you skip it.** Rounds work without it. Claude still searches the web, but it cannot open
> these pages with the program, so more facts in your feedback may be marked "not verified".

Then the entries: read `hooks/allowed_websites.txt` of the plugin (two folders above the
skill's), and show it **one group at a time**, in the file's order, each group under its
`# --` heading in plain words ("Indexes and public bodies", "Medical societies and guideline
bodies", "Journals", "Reference works"). Each entry in a code block of its own, so it copies
alone. An entry `*.name` is written as it stands. Never add, drop or change an entry, and
never show the file's comments. After each group: "Say **next** when these are in."

## 2. The check

After the last group, or whenever the learner says they are done: run `python3
<skill>/scripts/check_sites.py --json` in the shell, then `cme.py websites --work <work>
--result '<its JSON>'` and publish its `files`. Tell the learner in one line:

- none missing: "All N websites are allowed. Claude can now read them for your next rounds."
- some missing: "N of M are allowed. Still missing:" then each missing entry in its own code
  block, as in §1. A typo is the usual cause. Offer to check again when they have fixed it.
- `no_answer` or `not_checked` only: say that those sites did not answer just now, and that
  this is not something they need to fix.
- `proxy` false (no restriction found, as on a computer without the app's proxy): say the
  check found no restriction here, so nothing needs adding in this place.

The check reads only the front page of each site and keeps only host names and counts.

## 3. Declined, and later

- "Not now", or no answer: nothing to save. The offer does not come back; say that "set up my
  websites" works at any time.
- "No", "don't ask me again": `settings --config '{"websites_reminder": false}'`, publish its
  `files`, and say the same. Nothing about websites is then said unasked. Taken up later: set it
  back to true with the check.
- "Which websites should I add?" with a round's misses already recorded: `requests.md`
  ("Websites to add").

## 4. Questions

**Why can't Claude do it, or just remember?** Which websites a program may open is a setting of
your account, not of a chat, and the plugin cannot change it. A permission you give in a chat
lasts for that chat only.

**Is it safe?** The entries are public medical sites. The program that reads them sends no
cookies or sign-in, follows a redirect only to another site on the same list, and sends nothing
about you. The setting is your account's: programs Claude runs in your other chats can open these
sites too. You can remove an entry at any time.

**I am on the Free plan.** The plugin needs a paid plan (Pro or above), and the Free plan has no
Allowed websites.

**My organisation manages my account.** On a Team or Enterprise plan an Owner sets this for
everybody, under Organization settings → Capabilities, where it is called the domain allowlist.
Send them the list and ask them to add it.
