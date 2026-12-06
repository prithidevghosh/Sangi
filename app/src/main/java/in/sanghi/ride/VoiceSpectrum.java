package in.sanghi.ride;

/** Twelve log-spaced frequency bands from the existing 16 kHz, mono PCM stream. */
final class VoiceSpectrum {
  static final int BANDS = 12;
  private static final int N = 512;
  // 31.25 Hz per bin. Resolve low voices, vowels and higher sibilant sounds separately.
  private static final int[] EDGES = {2, 4, 6, 8, 11, 15, 21, 29, 40, 56, 78, 108, 160};
  private final double[] real = new double[N], imaginary = new double[N], window = new double[N];
  private final double[] cos = new double[N / 2], sin = new double[N / 2];
  private int filled;
  private volatile long visibleUntil, lastFrame, bands;

  VoiceSpectrum() {
    for (int i = 0; i < N; i++) window[i] = .5 - .5 * Math.cos(2 * Math.PI * i / (N - 1));
    for (int i = 0; i < N / 2; i++) {
      cos[i] = Math.cos(2 * Math.PI * i / N);
      sin[i] = -Math.sin(2 * Math.PI * i / N);
    }
  }

  long read(long now) {
    visibleUntil = now + 250;
    return now - lastFrame < 180 ? bands : 0;
  }

  void accept(byte[] pcm, int size, boolean assistantSpeaking, long now) {
    if (now >= visibleUntil || assistantSpeaking) {
      filled = 0;
      bands = 0;
      return;
    }
    for (int offset = 0; offset + 1 < size; offset += 2) {
      short sample = (short) ((pcm[offset] & 255) | pcm[offset + 1] << 8);
      int reversed = Integer.reverse(filled) >>> 23;
      real[reversed] = sample / 32768.0 * window[filled];
      imaginary[reversed] = 0;
      if (++filled == N) {
        bands = transform();
        lastFrame = now;
        filled = 0;
      }
    }
  }

  private long transform() {
    for (int size = 2; size <= N; size *= 2) {
      int half = size / 2;
      for (int start = 0; start < N; start += size) {
        for (int j = 0; j < half; j++) {
          int left = start + j, right = left + half, k = j * (N / size);
          double r = cos[k] * real[right] - sin[k] * imaginary[right];
          double im = sin[k] * real[right] + cos[k] * imaginary[right];
          real[right] = real[left] - r;
          imaginary[right] = imaginary[left] - im;
          real[left] += r;
          imaginary[left] += im;
        }
      }
    }
    long packed = 0;
    for (int band = 0; band < BANDS; band++) {
      double power = 0;
      for (int k = EDGES[band]; k < EDGES[band + 1]; k++)
        power += real[k] * real[k] + imaginary[k] * imaginary[k];
      double db = 10 * Math.log10(1e-12 + power * 16 / (N * N));
      int height = (int) Math.round(31 * Math.max(0, Math.min(1, (db + 56) / 46)));
      packed |= (long) height << (5 * band);
    }
    return packed;
  }
}
