# The round's episodes in the learner's Spotify

Only with `config.spotify` true (the learner asked for it) and picks given. **After** the final
feedback is sent and its save published, behind the scenes, with Claude's Spotify connector (its
tools may have to be loaded first):

1. **One at a time, the last pick first**, so that the round's first episode ends on top of the
   list: search for the episode by its title and show as `listen-match` printed them (one result
   is enough: `limit` 1), nothing about the round or the learner. Save it (`save_to_library`, the
   `uri` the search gave) only when its title and its show are the pick's own; another episode, or
   none: not saved. Wait for each save before the next.
2. **One line to the learner**: "Saved to Your Episodes in Spotify: N episodes." and the titles not
   found there, if any. The links in the feedback stay as they are.

The connector missing, a sign-in asked for or a save refused: stop there, one line ("Spotify asks
you to sign in again: say so when you have, and I save them"), and the round goes on. Never
remove anything from their library, never save anything but the picks, no second try unasked.

**Turning it on** ("save my episodes to Spotify"): `settings --work <work> --config '{"spotify": true}'`
(false: off again), publish its `files`, and say two things: Claude's Spotify connector has to be
connected and signed in, and Spotify itself can take played episodes off the list (Your Episodes,
the gear, "Remove played episodes").
