// Speech-to-text adapter. A dedicated provider only needs the same interface:
// isSupported(), start({ onText, onEnd, onError }), stop(), abort().

const MESSAGES = {
  "not-allowed": "Microphone access is blocked. Allow it in your browser settings, or type instead.",
  "service-not-allowed": "Speech recognition is not allowed in this browser. Please type instead.",
  "audio-capture": "No microphone was found. Please type instead.",
  "no-speech": "I didn't hear anything. Try again, or type instead.",
  "network": "Speech recognition could not reach its service. Please type instead.",
  "language-not-supported": "Speech recognition doesn't support this language. Please type instead.",
};

export class BrowserRecognizer {
  constructor(lang, scope = globalThis) {
    this.lang = lang;
    this.Recognition = scope.SpeechRecognition || scope.webkitSpeechRecognition;
    this.current = null;
  }

  isSupported() {
    return Boolean(this.Recognition);
  }

  // onText(text) reports the transcript so far. onEnd(text) is called once,
  // whether the user stopped or the browser did. onError(message) may precede it.
  start({ onText, onEnd, onError }) {
    this.abort();
    const recognition = new this.Recognition();
    recognition.lang = this.lang;
    recognition.continuous = true;
    recognition.interimResults = true;
    let text = "";

    recognition.onresult = (event) => {
      text = Array.from(event.results, (result) => result[0].transcript)
        .join(" ")
        .replace(/\s+/g, " ")
        .trim();
      onText(text);
    };
    recognition.onerror = (event) => {
      if (event.error !== "aborted") {
        onError(MESSAGES[event.error] || "Speech recognition failed. Please try again or type.");
      }
    };
    recognition.onend = () => {
      if (this.current !== recognition) return; // aborted
      this.current = null;
      onEnd(text);
    };

    this.current = recognition;
    try {
      recognition.start();
    } catch {
      this.current = null;
      onError("Speech recognition could not start. Please try again or type.");
      onEnd("");
    }
  }

  stop() {
    this.current?.stop();
  }

  // Stop and discard: no further callbacks for this recording.
  abort() {
    const recognition = this.current;
    this.current = null;
    recognition?.abort();
  }
}
