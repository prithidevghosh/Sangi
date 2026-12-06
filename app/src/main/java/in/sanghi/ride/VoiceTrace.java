package in.sanghi.ride;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.util.Log;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.UUID;
import org.json.JSONObject;

/** Per-session diagnostics for a developer-enabled installation. Files stay out of Android backup. */
final class VoiceTrace {
  private final File file;
  private long sequence;
  final String id = UUID.randomUUID().toString();

  VoiceTrace(Context context) {
    var root = context.getNoBackupFilesDir();
    var folder = new File(root, "voice-traces");
    boolean enabled = (context.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0
        && new File(root, "voice-debug.enabled").isFile();
    file = enabled && (folder.isDirectory() || folder.mkdir())
        ? new File(folder, System.currentTimeMillis() + "-" + id + ".jsonl") : null;
  }

  boolean enabled() {
    return file != null;
  }

  synchronized void event(String name, JSONObject details) {
    if (file == null) return;
    var line = RideFlow.json("seq", ++sequence, "time", Instant.now().toString(),
        "session", id, "event", name, "detail", details);
    try {
      Files.write(file.toPath(), (line + "\n").getBytes(StandardCharsets.UTF_8),
          StandardOpenOption.CREATE, StandardOpenOption.APPEND);
    } catch (IOException e) {
      Log.w("SangiLive", "Could not write the local conversation diagnostic");
    }
  }
}
