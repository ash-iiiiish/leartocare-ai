// Margaret's voice: natural audio from the server when available, otherwise the
// browser's own voice. Same shape either way: prime(), speak(message, { onEnd }), cancel().

// A moment of silence, played inside a tap so later audio is allowed to start.
const SILENCE = "data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA==";

export class MargaretVoice {
  constructor(fallback, fetchAudio, scope = globalThis) {
    this.fallback = fallback;
    this.fetchAudio = fetchAudio;
    this.scope = scope;
    this.player = scope.Audio ? new scope.Audio() : null;
    this.useServer = false;
    this.turn = 0; // changes on every speak and cancel, so late audio is dropped
    this.finish = null;
  }

  isSupported() {
    return Boolean((this.useServer && this.player) || this.fallback.isSupported());
  }

  prime() {
    this.fallback.prime();
    if (!this.player) return;
    this.player.src = SILENCE;
    this.player.play()?.catch(() => {});
  }

  async speak(message, { onEnd }) {
    this.cancel();
    const turn = this.turn;
    let ended = false;
    const finish = () => {
      if (ended) return;
      ended = true;
      this.release();
      this.finish = null;
      onEnd();
    };
    this.finish = finish;

    const useBrowser = () => {
      if (turn === this.turn && !ended) {
        this.release();
        this.fallback.speak(message.text, { onStart() {}, onEnd: finish });
      }
    };
    if (!this.useServer || !this.player) return useBrowser();

    try {
      const blob = await this.fetchAudio(message.id);
      if (turn !== this.turn) return;
      this.url = this.scope.URL.createObjectURL(blob);
      this.player.src = this.url;
      this.player.playbackRate = 0.92; // unhurried; pitch is preserved
      this.player.onended = finish;
      this.player.onerror = useBrowser;
      // Guards against audio that stalls without ending, which would keep the mic off.
      this.watchdog = setTimeout(() => this.cancel(), 10000 + message.text.length * 150);
      await this.player.play();
    } catch {
      useBrowser(); // busy, unavailable or blocked: she still speaks
    }
  }

  release() {
    clearTimeout(this.watchdog);
    if (!this.player) return;
    this.player.onended = this.player.onerror = null;
    if (this.url) {
      this.player.pause();
      this.scope.URL.revokeObjectURL(this.url);
      this.url = null;
    }
  }

  cancel() {
    this.turn += 1;
    const finish = this.finish;
    this.finish = null;
    this.release();
    this.fallback.cancel();
    finish?.();
  }
}
