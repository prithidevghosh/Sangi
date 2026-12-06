package in.sanghi.ride;

import static org.junit.Assert.*;
import org.junit.Test;

public class VoiceSpectrumTest {
  private static byte[] tone(int hz, int amplitude) {
    return tone(hz, amplitude, 16000);
  }

  private static byte[] tone(int hz, int amplitude, int sampleRate) {
    byte[] pcm = new byte[1024];
    for (int i = 0; i < 512; i++) {
      int sample = (int) (amplitude * Math.sin(i * 2 * Math.PI * hz / sampleRate));
      pcm[2 * i] = (byte) sample;
      pcm[2 * i + 1] = (byte) (sample >> 8);
    }
    return pcm;
  }

  private static int level(long bands, int band) {
    return (int) (bands >>> (5 * band)) & 31;
  }

  @Test public void voicePitchAndVolumeChangeTheActualBands() {
    VoiceSpectrum spectrum = new VoiceSpectrum(16000);
    spectrum.read(1000);
    spectrum.accept(tone(125, 1200), 1024, false, 1010);
    long soft = spectrum.read(1011);
    spectrum.accept(tone(125, 10000), 1024, false, 1020);
    long low = spectrum.read(1021);
    spectrum.accept(tone(1000, 10000), 1024, false, 1030);
    long high = spectrum.read(1031);
    assertTrue(level(low, 1) > level(soft, 1));
    assertTrue(level(low, 1) > level(low, 7));
    assertTrue(level(high, 7) > level(high, 1));
  }

  @Test public void silencePlaybackAndAnOffscreenMicProduceNoWave() {
    VoiceSpectrum spectrum = new VoiceSpectrum(16000);
    byte[] pcm = tone(125, 12000);
    spectrum.accept(pcm, pcm.length, false, 1000);
    assertEquals(0, spectrum.read(1010));
    spectrum.accept(pcm, pcm.length, false, 1020);
    assertNotEquals(0, spectrum.read(1021));
    spectrum.accept(pcm, pcm.length, true, 1030);
    assertEquals(0, spectrum.read(1031));
    spectrum.accept(new byte[1024], 1024, false, 1040);
    assertEquals(0, spectrum.read(1041));
    spectrum.accept(pcm, pcm.length, false, 1050);
    assertEquals(0, spectrum.read(1250));
    spectrum.accept(pcm, pcm.length, false, 1600);
    assertEquals(0, spectrum.read(1610));
  }

  @Test public void assistantWaveFollowsOnlyAudibleOutputAtTheSpeakerSampleRate() {
    VoiceSpectrum speaker = new VoiceSpectrum(24000);
    speaker.read(1000);
    byte[] high = tone(1000, 10000, 24000);
    speaker.acceptPlayback(high, 0, 256, 2400, 1000);
    speaker.acceptPlayback(high, 256, 768, 2528, 1000);
    assertEquals(0, speaker.read(1090));
    long audible = speaker.read(1122);
    assertTrue(level(audible, 7) > level(audible, 1));
    speaker.acceptPlayback(tone(125, 10000, 24000), 0, 1024, 2400, 1122);
    assertEquals(audible, speaker.read(1140));
    long low = speaker.read(1244);
    assertTrue(level(low, 1) > level(low, 7));
    speaker.clear();
    assertEquals(0, speaker.read(1245));
  }
}
