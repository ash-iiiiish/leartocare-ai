// Text-to-speech adapter: isSupported(), prime(), speak(text, { onStart, onEnd }), cancel().

const FEMALE_VOICE = /female|heera|veena|libby|sonia|maisie|hazel|susan|serena|kate|martha|moira|samantha|zira/i;

export function pickVoice(voices, lang) {
  const english = voices.filter((v) => v.lang.toLowerCase().startsWith("en"));
  const preferred = english.filter((v) => v.lang.replace("_", "-").toLowerCase() === lang.toLowerCase());
  return (
    preferred.find((v) => FEMALE_VOICE.test(v.name)) ||
    english.find((v) => FEMALE_VOICE.test(v.name)) ||
    preferred[0] ||
    english[0] ||
    null
  );
}

export class BrowserSynthesizer {
  constructor(lang, scope = globalThis) {
    this.lang = lang;
    this.synth = scope.speechSynthesis;
    this.Utterance = scope.SpeechSynthesisUtterance;
    this.finish = null;
  }

  isSupported() {
    return Boolean(this.synth && this.Utterance);
  }

  // Some browsers only allow speech that begins with a tap. Call this from one.
  prime() {
    if (this.isSupported()) this.synth.speak(new this.Utterance(""));
  }

  speak(text, { onStart, onEnd }) {
    this.cancel();
    if (!this.isSupported()) return onEnd();

    const utterance = new this.Utterance(text);
    utterance.voice = pickVoice(this.synth.getVoices(), this.lang);
    utterance.lang = utterance.voice?.lang || this.lang;
    // Slower and a little quieter: a gentler delivery for an older woman.
    utterance.rate = 0.85;
    utterance.pitch = 1.05;
    utterance.volume = 0.9;

    let done = false;
    // Some browsers never fire "end", which would leave the mic disabled.
    const watchdog = setTimeout(() => this.cancel(), 5000 + text.length * 120);
    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(watchdog);
      this.finish = null;
      onEnd();
    };
    this.finish = finish;
    utterance.onstart = onStart;
    utterance.onend = finish;
    utterance.onerror = finish;
    this.synth.speak(utterance);
  }

  cancel() {
    const finish = this.finish;
    this.finish = null;
    this.synth?.cancel();
    finish?.();
  }
}
