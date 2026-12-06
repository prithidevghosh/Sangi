package in.sanghi.fixture;

import android.app.Activity;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;

/** Another media app briefly takes focus between the quote and the rider's answer. */
public final class FocusInterruption extends Activity {
  @Override public void onCreate(Bundle saved) {
    super.onCreate(saved);
    var audio = getSystemService(AudioManager.class);
    var focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
        .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build())
        .setOnAudioFocusChangeListener(ignored -> {}).build();
    if (audio.requestAudioFocus(focus) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED)
      throw new IllegalStateException("Fixture could not take audio focus");
    new Handler(Looper.getMainLooper()).postDelayed(() -> {
      audio.abandonAudioFocusRequest(focus);
      finish();
    }, 450);
  }
}
