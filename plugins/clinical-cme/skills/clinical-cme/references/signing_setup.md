# Setting a page up for signing

Behind the scenes, on the artifact that holds the learner's cards: their Clinical CME page (an older
deck page: `deck_own.md`). At setup (`store.md` §5), after a close that names this file, when the learner
asks, and again when the cards move. Everybody who may open an artifact may write its
database by default, so a signature is the learner's only behind rules. No card is needed yet.
Never write to `signatures` (step 4 alone deletes there, on the learner's word), and never say that a claim is signed because of anything but the learner's own tap.

1. `get_artifact`: `read` must be `owner`, else stop. **Already set up?** Only when all of this holds:
   `db_rules_get` shows step 3's rules on `signatures` and `deck/signing`; `db_get` `deck/signing` has a `since` and no
   `setting_up`; and that `since` is the one the step's output names as ours, or one you wrote
   yourself in step 5 of this session. Then hand it over as below and stop here (the rule on `""` missing on the
   Clinical CME page: do step 3 first, nothing else). A `since`
   you cannot place so may be somebody else's: do every step below.
2. `db_write` `deck/signing`: `set` `{"setting_up": true}`, **before any rule is declared**, so that
   whatever stood there is gone. While it says `setting_up`, nothing in the deck counts.
3. `read_declaration`, then `declare_capabilities` with what is declared (on the Clinical CME page
   the full set of `store.md` §5; one refused as unavailable: leave it out), its `db` now `{"rules":
   [{"path": "", "read": "owner", "write": "owner"}, {"path": "signatures", "read": "owner", "write":
   "owner"}, {"path": "deck/signing", "read": "owner", "write": "owner"}]}`: the whole database is
   his alone. Other rules are kept, but one that lets anybody else read or write. Check them with `db_rules_get`.
4. **Then** `db_list` `signatures`, to its end: it must be empty. If it is not, stop and leave
   `setting_up` as it is: never adopt an entry you find there, whoever it says it is from. Tell the
   owner that nobody can vouch for the entries the deck holds: he can sign on cards once he has had them
   deleted. On a learner's own page: `settings --work <work> --signing entries`, publish, send its
   `signing.say`; no close asks again. When they say "delete my old signatures and set up signing": say
   how many there are, that what their bank has taken stays signed and the rest cannot be brought back,
   and offer to save a copy first (all of them, in a file with your message). After their yes delete every
   document of `signatures` and `deck/signatures`, and begin again at step 1.
5. `set` `deck/signing` to `{"setting_up": true}` once more, `db_get` it and take its `updatedAt`, the
   database's own time of a write made under the rules; `set` it to `{"since": "<that updatedAt>"}`,
   never a time of your own and with no `setting_up`. That is the time to hand over.

Stopped half-way: begin again at step 1. Setup and the move tell the learner not to
share the page: while shared nothing on it counts, and an editor could change its rules.

**Hand it over**: at setup `init … --signing '<since>'`; later `settings --work <work> --signing
'<since>'`, then publish its `files`: the view is open from that publish. For the owner of a signing page,
and for an older deck page: as `"signing"` in `--deck`.

**A step refused** (no database here, the page is shared): stop, and go on with what you were doing.
At setup leave `--signing` out, and tell the learner `signing.say`. Later: `settings --work <work> --signing
refused`, publish, and send its `signing.say`, if any, at the end of the preparation, with the reason in half a
line when they can mend it (a shared page). The next close asks again. Rounds never wait for it.
