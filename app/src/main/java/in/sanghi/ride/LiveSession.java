package in.sanghi.ride;

import static in.sanghi.ride.RideFlow.json;

import android.media.*;
import android.media.audiofx.AcousticEchoCanceler;
import android.os.*;
import android.util.Base64;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import okhttp3.*;
import org.json.*;

final class LiveSession extends WebSocketListener {
  final Voice owner;
  final RideFlow flow;
  final Handler main = new Handler(Looper.getMainLooper());
  final AtomicBoolean closed = new AtomicBoolean();
  final Object audioLock = new Object();
  final LinkedBlockingQueue<byte[]> audioQueue = new LinkedBlockingQueue<>(160);
  volatile boolean ready;
  volatile AudioRecord mic;
  volatile AudioTrack speaker;
  volatile long muteUntil;
  volatile WebSocket ws;

  LiveSession(Voice v, RideFlow f) {
    owner = v;
    flow = f;
  }

  long activityAt = SystemClock.elapsedRealtime();

  void watch() {
    if (closed.get()) return;
    int mode = owner.getSystemService(AudioManager.class).getMode();
    if (mode == AudioManager.MODE_IN_CALL || mode == AudioManager.MODE_IN_COMMUNICATION) {
      fail("Voice paused for a call. Return to Sanghi to review the ride.");
      return;
    }
    if (SystemClock.elapsedRealtime() - activityAt > 180000) {
      fail("Voice session ended after inactivity. Tap Talk to start again.");
      return;
    }
    main.postDelayed(this::watch, 1500);
  }

  void open() {
    main.postDelayed(this::watch, 1500);
    Backend.http
        .dispatcher()
        .executorService()
        .execute(
            () -> {
              try {
                var session = Backend.request("POST", "/v1/voice/sessions", json());
                String id = session.getString("id");
                if (!id.matches("[a-fA-F0-9.\\-]{32,100}")) throw new IllegalArgumentException("Invalid session ID");
                String path = "/v1/voice/sessions/" + id;
                if (closed.get()) {
                  Backend.request("DELETE", path, null);
                  return;
                }
                ws =
                    Backend.http.newWebSocket(
                        new Request.Builder()
                            .url(BuildConfig.API_ORIGIN + path + "/stream")
                            .header("Authorization", "Bearer " + session.getString("stream_token"))
                            .build(),
                        this);
                if (closed.get()) ws.cancel();
              } catch (Exception ex) {
                String reason = ex.getMessage();
                fail(
                    reason != null
                            && (reason.startsWith("Sanghi")
                                || reason.startsWith("This build")
                                || reason.startsWith("Another session"))
                        ? reason
                        : "Couldn’t reach Sanghi’s server. Check the Wi-Fi connection.");
              }
            });
    main.postDelayed(
        () -> {
          if (!ready && !closed.get()) fail("The voice service didn’t start. Try again.");
        },
        20000);
  }

  public void onMessage(WebSocket socket, String message) {
    if (closed.get()) return;
    try {
      var packet = new JSONObject(message);
      switch (packet.getString("type")) {
        case "ready" ->
            main.post(
                () -> {
                  if (!ready && !closed.get()) {
                    ready = true;
                    owner.caption = "Listening · speak naturally";
                    startAudio();
                  }
                });
        case "activity" -> main.post(() -> activityAt = SystemClock.elapsedRealtime());
        case "interrupt" -> flushAudio();
        case "audio" -> {
          if (!audioQueue.offer(Base64.decode(packet.getString("data"), Base64.DEFAULT)))
            fail("Audio playback couldn’t keep up. Restart the session.");
        }
        case "cancel" -> main.post(flow::pause);
        case "command" ->
            main.post(
                () -> {
                  if (closed.get()) return;
                  try {
                    flow.execute(
                        packet.getString("action"),
                        packet.getJSONObject("args"),
                        result ->
                            send(
                                json(
                                    "type",
                                    "result",
                                    "id",
                                    packet.optString("id"),
                                    "result",
                                    result)));
                  } catch (Exception e) {
                    fail("Couldn’t verify the Uber screen. Check Uber directly.");
                  }
                });
        default -> fail("Unexpected response from the voice service.");
      }
    } catch (Exception e) {
      fail("Unreadable voice service response.");
    }
  }

  void send(JSONObject p) {
    if (!closed.get() && ws != null) ws.send(p.toString());
  }

  void startAudio() {
    new Thread(
            () -> {
              AudioRecord rec = null;
              AcousticEchoCanceler echo = null;
              try {
                if (owner.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                    != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                  fail("Microphone permission is required.");
                  return;
                }
                int size =
                    Math.max(
                        3200,
                        AudioRecord.getMinBufferSize(
                            16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT));
                rec =
                    new AudioRecord(
                        MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                        16000,
                        AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT,
                        size);
                mic = rec;
                if (AcousticEchoCanceler.isAvailable()) {
                  echo = AcousticEchoCanceler.create(rec.getAudioSessionId());
                  if (echo != null) echo.setEnabled(true);
                }
                rec.startRecording();
                byte[] buf = new byte[1280];
                while (!closed.get()) {
                  int n = rec.read(buf, 0, buf.length);
                  if (n < 0) throw new IllegalStateException();
                  if (n == 0) continue;
                  // Keep silence timing while the speaker is active; never feed Sanghi's spoken
                  // "yes" back as the rider.
                  if (SystemClock.elapsedRealtime() < muteUntil) Arrays.fill(buf, 0, n, (byte) 0);
                  send(
                      json(
                          "type",
                          "audio",
                          "data",
                          Base64.encodeToString(buf, 0, n, Base64.NO_WRAP)));
                }
              } catch (Exception e) {
                if (!closed.get())
                  fail("Microphone unavailable. Check permission and end any active phone call.");
              } finally {
                if (rec != null) {
                  try {
                    rec.stop();
                  } catch (Exception ignored) {
                  }
                  rec.release();
                }
                mic = null;
                if (echo != null) echo.release();
              }
            },
            "sanghi-mic")
        .start();
    new Thread(
            () -> {
              AudioTrack track = null;
              try {
                int size =
                    Math.max(
                        4800,
                        AudioTrack.getMinBufferSize(
                            24000, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT));
                track =
                    new AudioTrack.Builder()
                        .setAudioAttributes(
                            new AudioAttributes.Builder()
                                .setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                                .build())
                        .setAudioFormat(
                            new AudioFormat.Builder()
                                .setSampleRate(24000)
                                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                                .build())
                        .setBufferSizeInBytes(size)
                        .build();
                speaker = track;
                track.play();
                while (!closed.get()) {
                  byte[] data = audioQueue.poll(150, TimeUnit.MILLISECONDS);
                  if (data == null) continue;
                  muteUntil = SystemClock.elapsedRealtime() + data.length / 48 + 220;
                  int off = 0;
                  while (off < data.length && !closed.get()) {
                    int n = track.write(data, off, data.length - off);
                    if (n <= 0) throw new IllegalStateException();
                    off += n;
                  }
                }
              } catch (Exception e) {
                if (!closed.get()) fail("Couldn’t play Gemini’s voice. Check the audio output.");
              } finally {
                if (track != null) {
                  synchronized (audioLock) {
                    speaker = null;
                    track.release();
                  }
                }
              }
            },
            "sanghi-speaker")
        .start();
  }

  void flushAudio() {
    audioQueue.clear();
    synchronized (audioLock) {
      if (speaker != null)
        try {
          speaker.pause();
          speaker.flush();
          speaker.play();
        } catch (Exception ignored) {
        }
    }
    muteUntil = 0;
  }

  public void onFailure(WebSocket w, Throwable e, Response r) {
    fail("Sanghi’s server disconnected. Check your connection and try again.");
  }

  public void onClosing(WebSocket w, int code, String reason) {
    w.close(code, null);
    fail("Voice session ended. Check Uber for an existing ride before trying again.");
  }

  void fail(String msg) {
    main.post(
        () -> {
          if (!closed.get()) {
            flow.message(msg);
            owner.stopSelf();
          }
        });
  }

  void close() {
    if (!closed.compareAndSet(false, true)) return;
    flow.pause();
    audioQueue.clear();
    if (ws != null) ws.close(1000, "Session ended");
  }
}
