# Voice pipeline

**How you call an agent by name, talk to it like a colleague, and hear the first word of the answer about a second later.** The code is in [`agent/voice/`](agent/voice/README.md) and [`client/src/modules/voice/`](client/src/modules/voice/).

## The idea

Real work takes minutes, and nobody wants to wait on the line that long. So talking and working are two jobs. The talker uses the agent's conversational model; the work uses its execution model, the same one unless you chose another. Both are on the agent's page.

- **The talker** answers at once. It thinks as little as the model allows, and it has no apps.
- **The agent** works in the background with your apps, under the same rules as for a written message.

You hear one person. The talker answers at once, says what the agent is doing right now, and tells you the result when it is there.

## The way of one sentence

```
  "Hey ROX", or a click on the agent while the mic is on
      │   your browser hears the name. No server of ours, no cost
      ▼
  the web app ── checks your login, reads the agent's saved name, voice and model
      │
      ▼
  a LiveKit room (WebRTC) with you and the agent in it
      │
      │  your voice, 32 ms at a time
      ▼
  Silero VAD ───► "somebody is talking" ───► "they paused" ───► "they are done"
      │                                          │                    │
      ▼                                          ▼                    │
  Sarvam Saaras, speech to text          prepare the answer now       │
                                                 │                    │
                         ┌───────────────────────┤                    │
                         ▼                       ▼                    │
              which language?  0.1 s     is this real work?  0.2 s    │
                         └───────────┬───────────┘                    │
                                     ▼                                │
                       the talker writes, sentence by sentence        │
                                     ▼                                │
                       Sarvam Bulbul turns each into sound            │
                                     │                                │
                                     └──────── held back until ◄──────┘
                                                   │
                                                   ▼
                                               you hear it

  Real work?  Your exact words ──► Postgres ──► the worker ──► policy server ──► your apps
                                      │
                                      └── every step comes back live, to the side panel and to the talker
```

## Why it is fast

| What we do | What it saves |
|---|---|
| **Answer early.** After 180 ms of silence we already write and speak the answer, but hold it back. If you go on talking, it is thrown away. If you are done, it plays | The answer is prepared inside the pause we have to wait for anyway |
| **Speak the first sentence** while the second is still being written | You never wait for the whole answer |
| **Keep connections warm.** Three open lines to the voice wait before you say anything | Over a second per connection |
| **Ask small questions at the same time:** which language, and is this work? | They run side by side, with a time limit |
| **Cut the silence** that the voice puts before the first word | Up to 0.3 s |
| **Say "hmm"** if nothing is ready 1 second after your last word | A real pause feels like thinking, not like a broken line |

## Why it feels like a person

- **It knows when you are done.** Half a second of silence ends your turn. If your last word is "and" or "लेकिन", it waits longer, because you are not done.
- **You can interrupt it.** It pauses the moment you speak. A cough or a "haan" lets it go on from the same spot. Real words stop it, and it remembers only what you actually heard.
- **It follows your language.** Say one sentence in Hindi and the next in English, and it answers in each. Your agent keeps its own voice in both.
- **Only real words count.** A cough, a noise, or a "hmm" that nobody asked for gets no answer and keeps no call open. After a question of the agent, "haan" is your answer.
- **It speaks up once.** After 6 quiet seconds with no work going on it says who it is and what it can do, or later in the call "Anything else?".
- **It does not leave you in silence.** While work runs and nobody talks, it says about every 5 seconds which step it is on. When something is done, has failed or needs you, it tells you once it is quiet.
- **It looks at you.** In the office the agent turns to you, nods and waves while you talk, and moves its hands while it answers.

## What it can't do, on purpose

- **It can't say that work is done when it is not.** It only knows a list that our code reads from the database: the running step, the result, the error.
- **It can't accept for you.** "Yes, send it" said out loud accepts nothing. You press Accept on the screen, as always. See [Controle_plane.md](Controle_plane.md).
- **It can't reach your apps.** It has three tools: start the work, stop the work, and look at the whiteboard, also for any days you ask about. For the last one the Manager walks to the board, reads it, comes back and tells you.
- **It can't be called by another website.** The voice server listens only on your own computer and refuses requests from web pages. Each call has a fresh key for one room.

Everything said is saved in the agent's chat, next to your written messages. An answer
of the talking model is saved with its trace: the check for work, what it decided, the whiteboard it read, the time and the tokens.

## What we measured

One call each on a home laptop with a recorded voice, when a small Sarvam model did the talking. This shows that the parts work together; it is not a speed benchmark.

| | Heard by the caller |
|---|---|
| Small talk: last word to first sound | 1.10 s |
| Real work: last word to "Checking the whiteboard now" | 1.20 s |
| Calling the agent to hearing "Hey, I'm listening" | 1.46 s |
| Interrupting it to silence (an earlier test version) | 0.49 s |

In the call, the Manager read the whiteboard in 5.6 s, and the agent told the result without being asked again.

## Good to know

- **Calls run on your own computer:** the browser reaches the voice server there.
- **Sarvam bills the hearing and speaking** to your key. The app's budgets count what the model says.
- **Names need a browser with speech recognition**, such as Chrome, and an open tab. Chrome sends the sound to Google to turn it into text while it waits for a name. The mic in the bar below the office turns that off.

## Where to look

| Question | File |
|---|---|
| Was a name called? | [`names.ts`](client/src/modules/voice/names.ts), [`listen.ts`](client/src/modules/voice/listen.ts) |
| Is somebody talking, and are they done? | [`ears.py`](agent/voice/ears.py) |
| Who talks when? | [`conversation.py`](agent/voice/conversation.py) |
| What does the talker know and say? | [`talker.py`](agent/voice/talker.py) |
| How does work start, and how is it followed? | [`chat.py`](agent/voice/chat.py), [`desk.py`](agent/voice/desk.py) |
| How does the agent move while you talk? | [`talk.ts`](client/src/modules/office/talk.ts) |
| What goes over the line? | [`call.schema.json`](shared/call.schema.json) |
