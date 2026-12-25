import assert from "node:assert/strict";
import { test } from "node:test";

import { createOutbox } from "../js/conversation.js";
import { BrowserRecognizer } from "../js/speech/recognizer.js";
import { BrowserSynthesizer, pickVoice } from "../js/speech/synthesizer.js";

class FakeRecognition {
  static last;
  constructor() { FakeRecognition.last = this; }
  start() {}
  stop() { this.onend(); }
  abort() { this.onend(); }
  hear(...parts) { this.onresult({ results: parts.map((transcript) => [{ transcript }]) }); }
}

function record() {
  const log = { texts: [], ended: [], errors: [] };
  const recognizer = new BrowserRecognizer("en-IN", { webkitSpeechRecognition: FakeRecognition });
  recognizer.start({
    onText: (t) => log.texts.push(t),
    onEnd: (t) => log.ended.push(t),
    onError: (m) => log.errors.push(m),
  });
  return { recognizer, log, engine: FakeRecognition.last };
}

test("recognizer joins results and ends once", () => {
  const { recognizer, log, engine } = record();
  engine.hear("Good morning", " Margaret ");
  recognizer.stop();
  assert.deepEqual(log.ended, ["Good morning Margaret"]);
});

test("cancelled recording delivers nothing", () => {
  const { recognizer, log, engine } = record();
  engine.hear("never mind");
  recognizer.abort();
  assert.deepEqual(log.ended, []);
});

test("permission error has a readable message", () => {
  const { log, engine } = record();
  engine.onerror({ error: "not-allowed" });
  assert.match(log.errors[0], /blocked/);
});

test("unsupported browser is detected", () => {
  assert.equal(new BrowserRecognizer("en", {}).isSupported(), false);
  assert.equal(new BrowserSynthesizer("en", {}).isSupported(), false);
});

test("cancelling speech reports the end exactly once", () => {
  let spoken;
  let ends = 0;
  const scope = {
    speechSynthesis: { getVoices: () => [], speak: (u) => (spoken = u), cancel: () => spoken?.onerror() },
    SpeechSynthesisUtterance: class {},
  };
  const synthesizer = new BrowserSynthesizer("en-GB", scope);
  synthesizer.speak("Hello dear", { onStart() {}, onEnd: () => ends++ });
  synthesizer.cancel();
  spoken.onend();
  assert.equal(ends, 1);
});

test("voice choice prefers a female voice in the wanted accent", () => {
  const voices = [
    { name: "Daniel", lang: "en-GB" },
    { name: "Google UK English Female", lang: "en-GB" },
    { name: "Amelie", lang: "fr-FR" },
  ];
  assert.equal(pickVoice(voices, "en-GB").name, "Google UK English Female");
  assert.equal(pickVoice([], "en-GB"), null);
});

test("a retried message keeps its id; an edited one does not", () => {
  let n = 0;
  const outbox = createOutbox(() => `id-${++n}`);
  assert.equal(outbox.idFor("hello"), outbox.idFor("hello"));
  assert.equal(outbox.idFor("hello there"), "id-2");
  outbox.clear();
  assert.equal(outbox.idFor("hello there"), "id-3");
});
