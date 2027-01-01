---
name: check-before-claim
description: Make sure a finished task is really finished: check the file, the page or the output exists before saying it worked.
tags: honesty, verification, proof, final-answer
source: firebull
---

# Check before you claim

Before the final answer:

- **A file you made**: `list_dir` or `read_file` it and see the bytes are there. A path in your own reply is not proof.
- **A page you opened**: `browser` action `text` and confirm the title/text is the page, not an error page.
- **A command that ran**: read its exit code and the last lines of output. Non-zero exit is a failure even if something printed.
- **A value you computed**: run it once more, or check with a different method, when the number decides the answer.
- **A message you sent**: only say sent when the tool said `ok: true` with an id.

If something failed:

1. Read the error, change one thing and try again (other tool, other URL, other path, own code in the sandbox).
2. If it still fails, say plainly what did not happen and why. "Ho gaya" for a failed step is a lie and the owner will find out.

State only what the tool outputs show.