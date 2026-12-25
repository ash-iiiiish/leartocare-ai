// Screen flow. The dock is in one state at a time:
// ready -> recording -> ready (with a draft) -> thinking -> speaking -> ready

import { ApiError, createApi } from "./api.js";
import { createOutbox } from "./conversation.js";
import { renderFeedback } from "./feedback.js";
import { createHistory } from "./history.js";
import { LevelMeter } from "./speech/level-meter.js";
import { BrowserRecognizer } from "./speech/recognizer.js";
import { BrowserSynthesizer } from "./speech/synthesizer.js";
import { MargaretVoice } from "./speech/voice.js";
import {
  $, addBubble, addTyping, fillBars, setLevels, setMood, showAlert, showSupport,
} from "./ui.js";

const config = window.APP_CONFIG;
const api = createApi(config.apiBase);
const outbox = createOutbox();
const history = createHistory();
const recognizer = new BrowserRecognizer(config.speechLang);
const voice = new MargaretVoice(
  new BrowserSynthesizer(config.voiceLang),
  (messageId) => api.audio(messageId),
);
const meter = new LevelMeter();
const CONSENT_KEY = "learntocare.micConsent";

let state = "ready";
let visit = 0; // changes on start and restart, so late responses are ignored
let paused = false;
let screenMode = null;
let support = null; // contacts from the server, usable even if it goes away
let soundOn = true;
let inputMode = "text";
let interimBubble = null;
let timer = null;

function setState(next) {
  state = next;
  const recording = next === "recording";
  document.querySelector(".dock").classList.toggle("is-recording", recording);
  $("recording").hidden = !recording;
  $("speaking").hidden = next !== "speaking";
  $("mic").disabled = next === "thinking" || next === "speaking";
  $("mic").setAttribute("aria-label", recording ? "Stop recording" : "Start recording");
  $("keyboard").disabled = next !== "ready";
  $("send").disabled = next !== "ready";
  $("end").disabled = next === "thinking";
  $("status").textContent = {
    ready: recognizer.isSupported() ? "Tap the mic to speak" : "Voice input isn't available in this browser. Type instead.",
    recording: "Tap the mic again when you've finished",
    thinking: "Margaret is thinking",
    speaking: "The mic is off while Margaret speaks",
  }[next];
}

// ---------- Paused, check-in and escalated screens ----------

const SCREENS = {
  paused: {
    title: "Simulation paused",
    text: "Take the time you need. Your conversation is kept.",
    resume: "Resume",
  },
  check_in: { title: "Are you okay?", resume: "I'm OK, continue", needsSupport: true, showSupport: true },
  escalated: { title: "Let's stop here", showSupport: true },
};

function showScreen(mode, text) {
  const screen = SCREENS[mode];
  stopRecording({ discard: true });
  voice.cancel();
  paused = true;
  screenMode = mode;
  $("overlay-title").textContent = screen.title;
  $("overlay-text").textContent = text || screen.text;
  $("resume").hidden = !screen.resume;
  $("resume").textContent = screen.resume || "";
  $("get-support").hidden = !screen.needsSupport;
  $("close").hidden = mode === "paused";
  showSupport(screen.showSupport ? support : null);
  showAlert("", "overlay-error");
  $("overlay").hidden = false;
  (screen.resume ? $("resume") : $("close")).focus();
}

function hideScreen() {
  paused = false;
  $("overlay").hidden = true;
}

const HELP_TEXT = "I've paused the simulation. Please talk to your trainer or supervisor.";

async function needHelp() {
  visit += 1; // a reply still on its way must not restart the roleplay
  const mine = visit;
  for (const typing of document.querySelectorAll(".typing")) typing.remove();
  setState("ready");
  showScreen("escalated", HELP_TEXT); // show contacts before waiting on the network
  try {
    const data = await api.requestSupport();
    if (mine === visit) $("overlay-text").textContent = data.message.text;
  } catch {
    if (mine === visit) {
      showAlert("This session couldn't be marked. Please contact your trainer directly.", "overlay-error");
    }
  }
}

// ---------- Margaret's voice ----------

function say(message) {
  if (!soundOn || !voice.isSupported()) return setState("ready");
  stopRecording({ discard: true });
  voice.cancel(); // end any earlier line before changing state
  setState("speaking");
  const mine = visit;
  voice.speak(message, {
    onEnd: () => {
      if (mine === visit && state === "speaking") setState("ready");
    },
  });
}

function addMargaret(message) {
  const { id, text } = message;
  addBubble("margaret", text, [
    { label: "Replay", run: () => (state === "ready" || state === "speaking") && !paused && say(message) },
    { label: "Copy", run: () => navigator.clipboard?.writeText(text).catch(() => {}) },
    {
      label: "Felt unrealistic",
      run: async (button) => {
        try {
          await api.flag(id);
          button.textContent = "Noted, thank you";
          button.disabled = true;
        } catch (error) {
          handle(error);
        }
      },
    },
  ]);
}

// ---------- Recording ----------

async function hasMicConsent() {
  try {
    if (localStorage.getItem(CONSENT_KEY) === "yes") return true;
  } catch { /* storage may be blocked */ }
  const dialog = $("mic-consent");
  dialog.returnValue = "no";
  dialog.showModal();
  await new Promise((resolve) => dialog.addEventListener("close", resolve, { once: true }));
  if (dialog.returnValue !== "yes") return false;
  try {
    localStorage.setItem(CONSENT_KEY, "yes");
  } catch { /* ask again next time */ }
  return true;
}

async function startRecording() {
  if (!recognizer.isSupported()) return openComposer();
  const mine = visit;
  if (!(await hasMicConsent())) return openComposer();
  if (mine !== visit || paused || state !== "ready") return;

  showAlert("");
  setState("recording");
  const before = $("draft").value.trim();
  const started = Date.now();
  $("timer").textContent = "0:00";
  timer = setInterval(() => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    $("timer").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  }, 500);

  recognizer.start({
    onText: (text) => {
      interimBubble ??= addBubble("student", "");
      interimBubble.classList.add("interim");
      interimBubble.querySelector(".bubble-text").textContent = text;
      $("transcript").scrollTop = $("transcript").scrollHeight;
    },
    onError: (message) => showAlert(message),
    onEnd: (text) => {
      finishRecording();
      if (!text) return;
      // The student checks the words first: a misheard word shouldn't count against them.
      openComposer([before, text].filter(Boolean).join(" ").slice(0, 600));
      inputMode = "voice";
      $("status").textContent = "Check the words, then press Send";
    },
  });

  const waves = [$("wave-left"), $("wave-right")];
  waves.forEach((wave) => wave.classList.remove("animate"));
  const live = await meter.start(12, (levels) => {
    setLevels(waves[0], [...levels].reverse());
    setLevels(waves[1], levels);
  });
  if (!live && state === "recording") waves.forEach((wave) => wave.classList.add("animate"));
}

function finishRecording() {
  clearInterval(timer);
  meter.stop();
  for (const wave of [$("wave-left"), $("wave-right")]) {
    wave.classList.remove("animate");
    setLevels(wave, null);
  }
  interimBubble?.remove();
  interimBubble = null;
  if (state === "recording") setState("ready");
}

function stopRecording({ discard = false } = {}) {
  if (state !== "recording") return;
  if (discard) {
    recognizer.abort();
    finishRecording();
  } else {
    recognizer.stop(); // onEnd delivers the text
  }
}

// ---------- Sending ----------

function openComposer(text) {
  $("composer").hidden = false;
  if (text !== undefined) $("draft").value = text;
  $("draft").focus();
}

function closeComposer() {
  $("composer").hidden = true;
  $("draft").value = "";
  inputMode = "text";
}

async function send(event) {
  event.preventDefault();
  const text = $("draft").value.trim();
  if (!text || state !== "ready" || paused) return;

  const mine = visit;
  const mode = inputMode;
  showAlert("");
  voice.prime();
  setState("thinking");
  closeComposer();
  const studentBubble = addBubble("student", text);
  const typing = addTyping();

  try {
    const data = await api.sendMessage(text, mode, outbox.idFor(text));
    if (mine !== visit) return;
    outbox.clear();
    typing.remove();
    setMood(data.resident.mood);
    if (data.message.speaker === "system") {
      // The safety service stepped in: out of character, and never spoken as Margaret.
      addBubble("system", data.message.text);
      support = data.support;
      setState("ready");
      return showScreen(data.session_status, data.message.text);
    }
    addMargaret(data.message);
    if (paused) return setState("ready");
    say(data.message);
  } catch (error) {
    if (mine !== visit) return;
    typing.remove();
    studentBubble.remove();
    setState("ready");
    openComposer(text); // nothing was recorded, so the student can retry
    inputMode = mode;
    handle(error);
  }
}

function handle(error) {
  if (!(error instanceof ApiError)) throw error;
  if (error.code === "session_not_found" || error.code === "invalid_session_token") {
    showWelcome(error.message);
  } else {
    showAlert(error.message);
  }
}

// ---------- Session ----------

function reset() {
  visit += 1;
  stopRecording({ discard: true });
  voice.cancel();
  outbox.clear();
  closeComposer();
  showAlert("");
  hideScreen();
  $("transcript").replaceChildren();
}

function view(name) {
  for (const id of ["welcome", "sim", "feedback"]) $(id).hidden = id !== name;
  toggleSide(false);
}

function showWelcome(message) {
  reset();
  view("welcome");
  renderHistory();
  showAlert(message, "welcome-error");
}

function showSession(data) {
  view("sim");
  $("resident-name").textContent = `${data.persona.name}, ${data.persona.age}`;
  $("resident-scenario").textContent = data.persona.scenario;
  support = data.support;
  voice.useServer = data.server_voice;
  setMood(data.resident.mood);
  renderHistory();
}

// ---------- Feedback ----------

function showFeedback({ assessment, messages, error, loading } = {}) {
  view("feedback");
  showAlert(error, "feedback-error");
  $("retry").hidden = !error;
  $("back").hidden = !error;
  $("again").hidden = Boolean(error || loading);
  $("feedback-note").textContent = loading ? "Preparing your feedback. This can take a little while." : "";
  if (assessment) renderFeedback(assessment, messages);
  else $("feedback-body").replaceChildren();
  $("feedback-title").focus();
}

async function finish() {
  visit += 1;
  const mine = visit;
  stopRecording({ discard: true });
  voice.cancel();
  showFeedback({ loading: true });
  try {
    const data = await api.end();
    if (mine === visit) showFeedback(data);
  } catch (error) {
    if (mine === visit) showFeedback({ error: error.message });
  }
}

function endSession() {
  if (paused || state === "thinking") return;
  const turns = document.querySelectorAll(".bubble.student:not(.interim)").length;
  if (turns < 3 && !confirm("A score needs at least 3 messages from you. End anyway?")) return;
  finish();
}

function backToConversation() {
  view("sim");
  setState("ready");
}

// ---------- Past sessions ----------

function toggleSide(open) {
  document.querySelector(".app").classList.toggle("show-side", open);
  $("toggle-side").setAttribute("aria-expanded", String(open));
}

function renderHistory() {
  const entries = history.list();
  $("history").replaceChildren(
    ...entries.map((entry) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = new Date(entry.date).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
      if (entry.id === api.current()?.id) button.setAttribute("aria-current", "true");
      button.addEventListener("click", () => openPast(entry));
      item.append(button);
      return item;
    }),
  );
  $("history-empty").hidden = entries.length > 0;
  $("clear-history").hidden = entries.length === 0;
}

async function openPast(entry) {
  if (paused && screenMode !== "paused") return toggleSide(false); // answer the safety screen first
  visit += 1;
  const mine = visit;
  stopRecording({ discard: true });
  voice.cancel();
  let data;
  try {
    data = await api.open(entry.id, entry.token);
  } catch (error) {
    if (error.code === "session_not_found") {
      history.remove(entry.id);
      renderHistory();
      return showWelcome("That session is no longer stored.");
    }
    return showWelcome(error.message);
  }
  if (mine !== visit) return;
  reset();
  showSession(data);
  for (const message of data.messages) {
    if (message.speaker === "margaret") addMargaret(message);
    else addBubble(message.speaker, message.text);
  }
  setState("ready");
  if (data.session_status === "ended") return showFeedback(data);
  if (data.session_status !== "active") {
    const note = [...data.messages].reverse().find((m) => m.speaker === "system");
    showScreen(data.session_status, data.session_status === "paused" ? "" : note?.text);
  }
}

async function clearHistory() {
  if (!confirm("Delete your past sessions? Sessions marked for a trainer are kept on the server.")) return;
  const inUse = $("sim").hidden ? null : api.current()?.id;
  for (const entry of history.list()) {
    if (entry.id === inUse) continue;
    try {
      await api.remove(entry.id, entry.token);
    } catch (error) {
      // Keep it listed if the server couldn't be reached, so it can be deleted later.
      if (error.status === 0 || error.status === 429) continue;
    }
    history.remove(entry.id);
  }
  renderHistory();
}

function newConversation() {
  const talking = !$("sim").hidden && !paused;
  if (talking && !confirm("Leave this conversation? You can reopen it from Past sessions.")) return;
  if (paused && screenMode !== "paused") return; // answer the safety screen first
  showWelcome("");
}

async function checkSetup() {
  let note = "";
  try {
    const health = await api.health();
    if (!health.llm_configured) note = "Setup needed: add GROQ_API_KEY to backend/.env and restart the server.";
    else if (health.llm_provider === "mock") note = "Demo mode: scripted replies and no real scoring.";
  } catch (error) {
    note = error.message;
  }
  $("setup-note").textContent = note;
  $("setup-note").hidden = !note;
}

async function start() {
  $("start").disabled = true;
  showAlert("", "welcome-error");
  voice.prime(); // must happen inside the tap
  try {
    const data = await api.createSession();
    reset();
    history.add({ ...api.current(), date: new Date().toISOString() });
    showSession(data);
    addMargaret(data.message);
    setState("ready");
    say(data.message);
  } catch (error) {
    showAlert(error.message, "welcome-error");
  } finally {
    $("start").disabled = false;
  }
}

async function pause() {
  stopRecording({ discard: true });
  voice.cancel();
  try {
    await api.pause();
    showScreen("paused");
  } catch (error) {
    handle(error);
  }
}

async function resume() {
  const wasCheckIn = screenMode === "check_in";
  try {
    await api.resume();
    hideScreen();
    if (wasCheckIn) addBubble("system", "You said you're okay to continue.");
  } catch (error) {
    // Stay on this screen: closing it could drop someone who needs help.
    showAlert(error.message, "overlay-error");
  }
}

// ---------- Wiring ----------

fillBars();
$("start").addEventListener("click", start);
$("new").addEventListener("click", newConversation);
$("again").addEventListener("click", () => showWelcome(""));
$("end").addEventListener("click", endSession);
$("retry").addEventListener("click", finish);
$("back").addEventListener("click", backToConversation);
$("clear-history").addEventListener("click", clearHistory);
$("toggle-side").addEventListener("click", () => toggleSide($("toggle-side").getAttribute("aria-expanded") !== "true"));
$("tips-button").addEventListener("click", () => {
  toggleSide(true);
  $("tips").open = true;
  $("tips").querySelector("summary").focus();
});
document.addEventListener("keydown", (event) => event.key === "Escape" && toggleSide(false));
$("pause").addEventListener("click", pause);
$("resume").addEventListener("click", resume);
$("help").addEventListener("click", needHelp);
$("get-support").addEventListener("click", needHelp);
$("close").addEventListener("click", () => {
  api.end().catch(() => {}); // records the session as closed; never scored
  showWelcome("");
});
$("mic").addEventListener("click", () => (state === "recording" ? stopRecording() : startRecording()));
$("cancel-recording").addEventListener("click", () => stopRecording({ discard: true }));
$("stop-audio").addEventListener("click", () => voice.cancel());
$("keyboard").addEventListener("click", () => openComposer());
$("discard").addEventListener("click", closeComposer);
$("composer").addEventListener("submit", send);
$("draft").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("composer").requestSubmit();
  }
});
$("sound").addEventListener("click", () => {
  soundOn = !soundOn;
  $("sound").setAttribute("aria-pressed", String(soundOn));
  $("sound").textContent = soundOn ? "🔊" : "🔇";
  if (!soundOn) voice.cancel();
});
setState("ready");
renderHistory();
checkSetup();
