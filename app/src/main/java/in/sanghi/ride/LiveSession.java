package in.sanghi.ride;

import static in.sanghi.ride.RideFlow.json;

import android.media.*;
import android.media.audiofx.AcousticEchoCanceler;
import android.os.*;
import android.util.Base64;
import android.util.Log;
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
  volatile long playbackUntil;
  boolean heardUser;
  static final String TAG = "SangiLive";
  static final String LISTENING = "Listening · pause after speaking for a reply";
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
      fail("Voice paused for a call. Return to Sangi to talk again.");
      return;
    }
    if (SystemClock.elapsedRealtime() - activityAt > 180000) {
      fail("Voice session ended after inactivity. Tap Talk to start again.");
      return;
    }
    main.postDelayed(this::watch, 1500);
  }

  void open() {
    startAudio();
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
                            && (reason.startsWith("Sangi")
                                || reason.startsWith("This build")
                                || reason.startsWith("Another session"))
                        ? reason
                        : "Couldn’t reach Sangi’s server. Check the Wi-Fi connection.");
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
                    owner.caption = LISTENING;
                    Log.i(TAG, "Gemini Live connected");
                  }
                });
        case "activity" -> main.post(() -> {
          activityAt = SystemClock.elapsedRealtime();
          if (!heardUser) Log.i(TAG, "Gemini detected input speech");
          heardUser = true;
        });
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

  // Used only to decide whether to greet. Every live microphone frame goes to Gemini.
  static boolean hasVoiceLevel(byte[] pcm, int size) {
    long energy = 0;
    for (int i = 0; i + 1 < size; i += 2) {
      int sample = (short) ((pcm[i] & 255) | (pcm[i + 1] << 8));
      energy += (long) sample * sample;
    }
    return energy > (long) (size / 2) * 180 * 180;
  }

  void sendAudio(byte[] pcm, int size) {
    send(json("type", "audio", "data", Base64.encodeToString(pcm, 0, size, Base64.NO_WRAP)));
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
                boolean echoEnabled = false;
                if (AcousticEchoCanceler.isAvailable()) {
                  try {
                    echo = AcousticEchoCanceler.create(rec.getAudioSessionId());
                    if (echo != null) {
                      echo.setEnabled(true);
                      echoEnabled = echo.getEnabled();
                    }
                  } catch (RuntimeException ignored) {
                    // Devices without a usable echo canceller use the playback guard below.
                  }
                }
                rec.startRecording();
                Log.i(TAG, "Microphone started, echo cancellation=" + echoEnabled);
                byte[] buf = new byte[1280]; // 40 ms at 16 kHz.
                ArrayDeque<byte[]> connecting = new ArrayDeque<>();
                boolean spokeWhileConnecting = false;
                boolean firstFrame = true;
                while (!closed.get()) {
                  int n = rec.read(buf, 0, buf.length);
                  if (n < 0) throw new IllegalStateException();
                  if (n == 0) continue;
                  if (!ready) {
                    if (connecting.size() == 500) connecting.removeFirst();
                    connecting.addLast(Arrays.copyOf(buf, n));
                    spokeWhileConnecting |= hasVoiceLevel(buf, n);
                    continue;
                  }
                  if (firstFrame) {
                    firstFrame = false;
                    if (!spokeWhileConnecting && !hasVoiceLevel(buf, n)) send(json("type", "greet"));
                    for (byte[] frame : connecting) sendAudio(frame, frame.length);
                    connecting.clear();
                  }
                  // Protect ride confirmations from speaker echo. Outside a ride, an
                  // echo-cancelled microphone stays live so the user can interrupt.
                  if ((!echoEnabled || flow.stage != RideFlow.Stage.IDLE)
                      && SystemClock.elapsedRealtime() < playbackUntil) Arrays.fill(buf, 0, n, (byte) 0);
                  sendAudio(buf, n);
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
                                .setUsage(AudioAttributes.USAGE_MEDIA)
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
                boolean speaking = false;
                boolean loggedPlayback = false;
                while (!closed.get()) {
                  if (!loggedPlayback && track.getPlaybackHeadPosition() > 0) {
                    Log.i(TAG, "Gemini audio played on Android output");
                    loggedPlayback = true;
                  }
                  byte[] data = audioQueue.poll(150, TimeUnit.MILLISECONDS);
                  if (data == null) {
                    if (speaking && SystemClock.elapsedRealtime() >= playbackUntil) {
                      speaking = false;
                      owner.caption = LISTENING;
                    }
                    continue;
                  }
                  if (!speaking) {
                    speaking = true;
                    owner.caption = "Sangi is speaking";
                    Log.i(TAG, "Gemini reply audio received");
                  }
                  playbackUntil = SystemClock.elapsedRealtime() + data.length / 48 + 220;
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
    playbackUntil = 0;
  }

  public void onFailure(WebSocket w, Throwable e, Response r) {
    fail("Sangi’s server disconnected. Check your connection and try again.");
  }

  public void onClosing(WebSocket w, int code, String reason) {
    w.close(code, null);
    fail("Voice session ended. Tap the microphone to talk again.");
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
