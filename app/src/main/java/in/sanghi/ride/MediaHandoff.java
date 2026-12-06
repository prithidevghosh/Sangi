package in.sanghi.ride;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.media.AudioPlaybackConfiguration;
import android.os.Handler;
import java.util.List;
import java.util.UUID;

/** Keeps video audio from becoming spoken consent while moving from YouTube to Uber. Main thread only. */
final class MediaHandoff {
  private final AudioManager audio;
  private final Handler main;
  private AudioFocusRequest focus;
  private AudioManager.AudioPlaybackCallback playback;
  private boolean held;
  private String quietEpoch = "";

  MediaHandoff(Context ctx, Handler main) {
    audio = ctx.getSystemService(AudioManager.class);
    this.main = main;
  }

  void acquire() {
    if (held || audio == null) return;
    close();
    try {
      var listener = new AudioManager.AudioPlaybackCallback() {
        @Override public void onPlaybackConfigChanged(List<AudioPlaybackConfiguration> configs) {
          if (playback == this && competingMedia(configs)) quietEpoch = "";
        }
      };
      audio.registerAudioPlaybackCallback(listener, main);
      playback = listener;
      focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE)
          .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
              .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
          .setOnAudioFocusChangeListener(change -> {
            if (playback != listener) return;
            if (change != AudioManager.AUDIOFOCUS_GAIN) quietEpoch = "";
            held = change == AudioManager.AUDIOFOCUS_GAIN;
          }, main).build();
      held = audio.requestAudioFocus(focus) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
      if (!held) close();
    } catch (SecurityException | IllegalStateException unavailable) {
      close();
    }
  }

  private static boolean competingMedia(List<AudioPlaybackConfiguration> configs) {
    for (var config : configs) {
      int usage = config.getAudioAttributes().getUsage();
      if (usage == AudioAttributes.USAGE_MEDIA || usage == AudioAttributes.USAGE_GAME
          || usage == AudioAttributes.USAGE_UNKNOWN) return true;
    }
    return false;
  }

  String epoch() {
    if (!held) return "";
    try {
      if (competingMedia(audio.getActivePlaybackConfigurations())) quietEpoch = "";
      else if (quietEpoch.isEmpty()) quietEpoch = UUID.randomUUID().toString();
    } catch (SecurityException | IllegalStateException unavailable) {
      quietEpoch = "";
    }
    return quietEpoch;
  }

  void close() {
    held = false;
    quietEpoch = "";
    var old = playback;
    playback = null;
    if (old != null) audio.unregisterAudioPlaybackCallback(old);
    if (focus != null) audio.abandonAudioFocusRequest(focus);
    focus = null;
  }
}
