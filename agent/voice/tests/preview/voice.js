/* The voice page: carries your voice and Mira's over WebRTC, and shows what was said and which jobs are running. */
(() => {
"use strict";
const LK = window.LivekitClient, $ = (s) => document.querySelector(s), face = window.voiceFace ?? { setState() {}, setLevel() {} };
const names = Object.fromEntries([...$("#language").options].slice(1).map((o) => [o.value, o.text]));
const encode = (m) => new TextEncoder().encode(JSON.stringify(m));
let room = null, meters = null, rest = 0, testing = false, talking = false, heard = "";

const say = (text, live = false) => { $("#said").textContent = text; $("#said").dataset.who = "you"; $("#said").classList.toggle("live", live); };
const you = (text) => { $("#you").textContent = text; };
const note = (text, bad = false) => { $("#note").textContent = text; $("#note").classList.toggle("bad", bad); };
const mic = () => ({ echoCancellation: true, noiseSuppression: $("#noise").checked, autoGainControl: true });
const send = (m) => room?.localParticipant.publishData(encode(m), { reliable: true });

function show(on) {
  $("#start").hidden = on;
  $("#mute").hidden = $("#end").hidden = $("#echo").hidden = !on;
}

// ---------- the face follows real loudness ----------
function meter(track) {
  const node = meters.createMediaStreamSource(new MediaStream([track])), an = meters.createAnalyser(), buf = new Float32Array(512);
  an.fftSize = 512;
  node.connect(an);
  return { read() { an.getFloatTimeDomainData(buf); let s = 0; for (const v of buf) s += v * v; return Math.min(1, Math.pow(Math.sqrt(s / buf.length) * 7, .7)); }, stop() { node.disconnect(); } };
}
let mine = null, theirs = null;
function tick() {
  if (!room) return;
  face.setLevel((testing || talking ? theirs : mine)?.read() ?? 0);
  requestAnimationFrame(tick);
}
function listen() { clearTimeout(rest); face.setState("listening"); }
function relax(ms) { clearTimeout(rest); rest = setTimeout(() => face.setState("idle"), ms); }

// ---------- what the agent's ears report ----------
const on = {
  speech() { if (testing) return; talking = false; listen(); note("Listening"); },
  resume() { if (!testing) listen(); },
  text(m) { if (testing) return; you(""); say(m.text, !m.final); },
  noise() { if (testing) return; note("Heard a sound, but no words."); relax(600); },
  turn(m) {
    if (testing) return;
    say(m.text);
    const parts = [names[m.language] ?? (names[$("#language").value] || ""), m.ms.text === null ? "final text never arrived" : `text ready ${m.ms.text} ms after you stopped`, m.pauses ? `joined ${m.pauses} pause${m.pauses > 1 ? "s" : ""}` : ""];
    heard = parts[0];
    note(parts.filter(Boolean).join(", "));
    relax(3000);
  },
  thinking() { if (!talking) listen(); },
  speaking() { talking = true; clearTimeout(rest); face.setState("speaking"); },
  agent(m) { if ($("#said").dataset.who !== "mira") you($("#said").textContent); say(m.text); $("#said").dataset.who = "mira"; },
  latency(m) { note(`${heard ? heard + ". " : ""}Answered in ${(m.ms / 1000).toFixed(1)} s${m.hum ? ", hmm first" : ""}`); },
  quiet() { talking = false; relax(200); },
  carry_on() { note("Mira kept going."); },
  job(m) { job(m); },
  echo_start(m) { testing = true; clearTimeout(rest); face.setState("speaking"); say("Stay quiet and keep your speakers on"); note(`Playing the agent's voice for ${m.seconds} seconds.`); $("#echo").disabled = true; },
  echo_result(m) {
    testing = false;
    $("#echo").disabled = false;
    say(m.triggers ? `It heard itself ${m.triggers} time${m.triggers > 1 ? "s" : ""}` : "No echo got through");
    note(m.triggers ? "Lower the speaker volume or use headphones, then test again." : `It never mistook its own voice for yours in ${m.seconds} seconds.`);
    relax(0);
  },
  error(m) { note(m.message, true); },
};

// ---------- background jobs ----------
const el = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text ?? "", className: cls ?? "" });
function job(m) {
  const li = el("li", "", m.state), now = m.steps.filter((s) => !s.done).map((s) => s.doing).join(", "), done = m.steps.filter((s) => s.done).length;
  li.id = m.id;
  li.append(el("b", m.request));
  if (m.approval) {
    const dl = el("dl"), row = el("div");
    for (const [k, v] of Object.entries(m.approval.details)) dl.append(el("dt", k[0].toUpperCase() + k.slice(1)), el("dd", Array.isArray(v) ? v.join(", ") : v));
    for (const [text, yes] of [["Approve", true], ["Reject", false]]) {
      const b = el("button", text);
      b.addEventListener("click", () => { row.querySelectorAll("button").forEach((x) => { x.disabled = true; }); send({ type: "decide", job: m.id, approval: m.approval.id, yes }); });
      row.append(b);
    }
    li.append(el("p", `${m.approval.action}?`), dl, row);
  } else li.append(el("p", { running: now || (done ? "Putting it together" : "Starting"), cancelled: "Stopped" }[m.state] ?? m.result));
  const old = document.getElementById(m.id);
  if (old && old.className === li.className) old.replaceWith(li);
  else { old?.remove(); $("#jobs").prepend(li); }
}

// ---------- call ----------
async function start() {
  $("#start").disabled = true;
  say("");
  you("");
  $("#jobs").replaceChildren();
  note("Connecting. Allow the microphone if your browser asks.");
  meters = new AudioContext();
  const r = room = new LK.Room({ audioCaptureDefaults: mic() });
  try {
    const res = await fetch("/call", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ language: $("#language").value }) });
    const call = await res.json();
    if (!res.ok) throw new Error(call.error);
    r.on(LK.RoomEvent.DataReceived, (bytes, _who, _kind, topic) => { if (topic === "ears") { const m = JSON.parse(new TextDecoder().decode(bytes)); on[m.type]?.(m); } })
      .on(LK.RoomEvent.TrackSubscribed, (t) => { if (t.kind === "audio") { t.attach($("#agent")); theirs = meter(t.mediaStreamTrack); } })
      .on(LK.RoomEvent.Reconnecting, () => note("Connection dropped. Reconnecting.", true))
      .on(LK.RoomEvent.Reconnected, () => note("Reconnected. Keep talking."))
      .on(LK.RoomEvent.Disconnected, () => { if (room === r) stop("The call ended."); });
    await r.connect(call.url, call.token);
    const pub = await r.localParticipant.setMicrophoneEnabled(true, mic());
    mine = meter(pub.track.mediaStreamTrack);
    show(true);
    note("Say something. Mira is listening.");
    tick();
  } catch (e) {
    const denied = e.name === "NotAllowedError", missing = e.name === "NotFoundError";
    stop(denied ? "The microphone is blocked. Allow it in the address bar, then start again." : missing ? "No microphone found. Plug one in, then start again."
      : e instanceof TypeError ? "The preview server isn't answering. Start server.py, then try again." : `Could not start: ${e.message}`, true);
  }
}
function stop(why = "Call ended.", bad = false) {
  const r = room;
  room = null;
  testing = talking = false;
  mine = theirs = null;
  r?.disconnect();
  meters?.close();
  meters = null;
  show(false);
  $("#start").disabled = $("#echo").disabled = false;
  $("#mute").setAttribute("aria-pressed", false);
  relax(0);
  note(why, bad);
}

$("#start").addEventListener("click", start);
$("#end").addEventListener("click", () => stop());
$("#mute").addEventListener("click", async () => {
  const mute = $("#mute").getAttribute("aria-pressed") !== "true", pub = room.localParticipant.getTrackPublication(LK.Track.Source.Microphone);
  await (mute ? pub.mute() : pub.unmute());
  $("#mute").setAttribute("aria-pressed", mute);
  $("#mute").title = mute ? "Unmute microphone" : "Mute microphone";
  $("#mute").setAttribute("aria-label", $("#mute").title);
  if (!mute) mine = meter(pub.track.mediaStreamTrack);
  note(mute ? "Microphone is off." : "Microphone is on.");
});
$("#echo").addEventListener("click", () => send({ type: "echo_test" }));
$("#language").addEventListener("change", () => send({ type: "language", code: $("#language").value }));
$("#noise").addEventListener("change", async () => {
  const track = room?.localParticipant.getTrackPublication(LK.Track.Source.Microphone)?.track;
  if (!track) return;
  await track.restartTrack(mic());
  mine = meter(track.mediaStreamTrack);
});
if (!LK) { $("#start").disabled = true; note("Could not load the LiveKit library. Check your internet connection and reload.", true); }
})();
