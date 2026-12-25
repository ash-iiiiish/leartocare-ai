// Reads microphone volume for the recording waveform. Audio stays in the page:
// nothing is recorded or sent.

export class LevelMeter {
  constructor() {
    this.generation = 0;
    this.cleanup = null;
  }

  // Calls onLevels([0..1, ...]) each frame. Returns false if unavailable,
  // so the caller can show a plain animation.
  async start(bands, onLevels) {
    this.stop();
    const generation = this.generation;
    // On Android a second microphone stream can stop speech recognition.
    if (/Android/i.test(navigator.userAgent) || !navigator.mediaDevices?.getUserMedia) return false;

    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      return false;
    }
    const release = () => stream.getTracks().forEach((track) => track.stop());
    if (generation !== this.generation) {
      release(); // recording ended while we waited for permission
      return true;
    }

    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 128;
    analyser.smoothingTimeConstant = 0.7;
    context.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);

    let frame;
    const draw = () => {
      analyser.getByteFrequencyData(data);
      // The lower bins carry most of the energy of speech.
      onLevels(Array.from({ length: bands }, (_, i) => data[i + 1] / 255));
      frame = requestAnimationFrame(draw);
    };
    draw();

    this.cleanup = () => {
      cancelAnimationFrame(frame);
      release();
      context.close();
    };
    return true;
  }

  stop() {
    this.generation += 1;
    this.cleanup?.();
    this.cleanup = null;
  }
}
