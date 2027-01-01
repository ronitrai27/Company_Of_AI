# Voice calls

Turn on the mic below the office and say "Hey" and an agent's name or role, or click the agent. It waves, turns to you, and you talk.
ROX is only an example: the names are the ones you gave your team, and a new name works at once.

```
browser: hears the name (its own speech to text, client/src/modules/voice/)
   -> POST /api/calls (web app: checks the login, reads the agent's saved name and voice)
   -> POST /call      (this server, port 8091) -> a LiveKit room with the agent in it

in the room:  your voice -> ears.py (are you done?) + stt.py -> conversation.py -> talker.py -> tts.py -> mouth.py
                                                                       |
                                                          real work: a normal run (chat.py)
                                                                       v
                                              the worker, the policies, Accept and Reject, the side panel
```

- **Two models.** A small fast one talks, so an answer comes in about a second. It has no apps and no access to your company. When you
  ask for real work, your exact words become a run of the real agent, the same as a written message.
- **What it knows about work** comes from the database only (`desk.py`): the step a run is on, its result, and what waits for you.
- **Accept is a click.** A spoken yes accepts nothing.
- **Everything is saved** in the chat of the side panel, as it was heard. Cut an agent off, and only what you heard is saved.
- **With its trace.** Under an answer you see the check for work, what the talking model decided, the whiteboard it read, the time
  and the tokens (`traces.py`). The talking model has reasoning off, so there is no thinking to show.
- **The call ends** when you say bye, after 25 s of silence with no work going on, or after 15 minutes. Work goes on.

## Run it

`docker compose up -d --build worker voice`, with `SARVAM_API_KEY` in `.env`. Calls work on your own computer: the browser reaches
LiveKit on 127.0.0.1. `compose.server.yaml` leaves the voice server out.

Without Docker, from this folder: `uv run setup.py` once, then `uv run --env-file ../../.env server.py`.

## Files

| File | What it does |
|---|---|
| `server.py` | Answers the web app: is there a voice, start a call. Refuses web pages |
| `livekit_server.py`, `setup.py` | Runs LiveKit; gets it and the voice detector |
| `call.py` | One call: joins the room, sound in, sound out, messages to the page |
| `conversation.py` | Who talks when: early answers, interrupting, updates every 5 s, news |
| `ears.py`, `vad.py`, `stt.py`, `language.py` | Is somebody talking, are they done, what did they say, in which language |
| `talker.py` | The prompt of the talking model, its three tools (start work, stop work, look at the whiteboard), and the quick check if something is work |
| `tts.py`, `mouth.py`, `words.py` | Text to sound, playing and pausing it, cutting text into sentences |
| `traces.py` | The steps behind one spoken answer, saved like the trace of a written message |
| `chat.py`, `desk.py`, `agent.py` | The database: saves the talk, gives and stops work, follows it. Who is called |
