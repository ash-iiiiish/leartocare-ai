import assert from "node:assert/strict";
import { test } from "node:test";

import { MargaretVoice } from "../js/speech/voice.js";

function setup(fetchAudio) {
  const log = { browser: [], played: 0, ends: 0 };
  class Audio {
    play() {
      if (this.src.startsWith("blob:")) log.played += 1;
      log.player = this;
      return Promise.resolve();
    }
    pause() {}
  }
  const fallback = {
    isSupported: () => true,
    prime() {},
    cancel() {},
    speak: (text, { onEnd }) => {
      log.browser.push(text);
      onEnd();
    },
  };
  const URL = { createObjectURL: () => "blob:1", revokeObjectURL() {} };
  const voice = new MargaretVoice(fallback, fetchAudio, { Audio, URL });
  voice.useServer = true;
  const say = () => voice.speak({ id: "m1", text: "Oh dear." }, { onEnd: () => log.ends++ });
  return { voice, log, say };
}

test("plays the server voice and ends once", async () => {
  const { log, say } = setup(async () => "audio");
  await say();
  log.player.onended();
  assert.deepEqual([log.played, log.ends, log.browser], [1, 1, []]);
});

test("falls back to the browser voice when the server can't", async () => {
  const { log, say } = setup(async () => Promise.reject(new Error("busy")));
  await say();
  assert.deepEqual([log.browser, log.ends], [["Oh dear."], 1]);
});

test("audio that arrives after stopping is not played", async () => {
  let deliver;
  const { voice, log, say } = setup(() => new Promise((resolve) => (deliver = resolve)));
  const speaking = say();
  voice.cancel();
  deliver("audio");
  await speaking;
  assert.deepEqual([log.played, log.ends, log.browser], [0, 1, []]);
});
