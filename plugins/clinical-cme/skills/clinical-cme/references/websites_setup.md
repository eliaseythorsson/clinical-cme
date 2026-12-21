# The websites setup (issue #599, ADR 0038)

Read when `open` or `start` prints `websites` (`state` `setup` or `changed`), when the learner
asks to set up or check their websites ("check my websites", "which websites do I need"), and
from setup (`onboarding.md` §4). Offer it once in a conversation, between rounds or after the
first message's answer, never in place of a round: a round never waits for it.

## 1. What to show (lightly adapted; for `changed`, only the added entries and §3)

> **One more setting, about two or three minutes, once.**
>
> While Claude checks your answers against their sources, it reads pages from a short list of
> medical websites: regulators, medical societies, journal publishers and PubMed. Your account
> has a list of **Allowed websites** that the program checking your sources may read.
> Claude asks before reading a website it has not been allowed, in every conversation, and
> cannot remember your answer from one conversation to the next. This setting does last. You
> fill it in once, by hand, and the sources are read without stopping to ask you.
>
> **Where.** In a web browser on a computer, at [claude.ai](https://claude.ai) (not the phone
> app): your name or initials in the lower left corner → **Settings** → **Capabilities**. Under
> **Allowed websites**, choose **Add a website** (in some versions: **Manage**, then **Add**)
> and add the entries below, one at a time, exactly as written. Leave the other choices on
> that page as they are.
>
> **Not this one.** "Site permissions" (or "Allow all sites") is a different setting, for
> Claude's browser. It is not needed; leave it as it was.
>
> **What these sites see.** Only a request for a public page, as when you open it yourself.
> Nothing about you or your answers is sent to them, and the plugin reads only sites on its
> own list.
>
> **If you skip it.** Rounds work the same. A source that cannot be read is marked "not
> verified" in your feedback instead of checked.

Then the entries: read `hooks/allowed_websites.txt` of the plugin (two folders above the
skill's), and show it **one group at a time**, in the file's order, each group under its
`# --` heading in plain words ("Indexes and public bodies", "Medical societies and guideline
bodies", …). Each entry in a code block of its own, so it copies alone on a phone and on a
computer. An entry `*.name` is written as it stands. Never add, drop or change an entry, and
never show the file's comments. After each group: "Say **next** when these are in."

## 2. The check

After the last group, or whenever the learner says they are done: run `python3
<skill>/scripts/check_sites.py --json` in the shell, then `cme.py websites --work <work>
--result '<its JSON>'` and publish its `files`. Tell the learner in one line:

- none missing: "All N websites are allowed. Sources will be read without asking you."
- some missing: "N of M are allowed. Still missing:" then each missing entry in its own code
  block, as in §1. A typo is the usual cause. Offer to check again when they have fixed it.
- `no_answer` or `not_checked` only: say that those sites did not answer just now, and that
  this is not something they need to fix.
- `proxy` false (no restriction found, as on a computer without the app's proxy): say the
  check found no restriction here, so nothing needs adding in this place.

The check reads only the front page of each site and keeps only host names and counts.

## 3. Declined, and later

- "Not now": nothing to save; the reminder comes back in a later round.
- "Don't ask me again": `settings --config '{"websites_reminder": false}'`, publish its `files`,
  and say that "set up my websites" brings it back.
- "Which websites should I add?" with a round's misses already recorded: `requests.md`
  ("Websites to add").

## 4. Questions

**Why can't Claude just remember?** Claude's approval of a website lasts one conversation.
The account's list is the one thing that lasts between them.

**Is it safe?** The entries are public medical sites. The program that reads them sends no
cookies or sign-in, follows a redirect only to another site on the same list, and sends nothing
about you. Adding a site lets that program read the site's public pages, nothing
more.

**I am on the Free plan.** The plugin needs a paid plan (Pro or above); on Free the setting
cannot hold these sites.

**My organisation manages my account.** An Owner of the organisation holds this setting; send
them the list and ask them to add it, or ask whether it can be set for you.

**Can Claude enter them for me?** Not yet; for now they are added by hand.
