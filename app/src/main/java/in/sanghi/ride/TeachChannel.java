package in.sanghi.ride;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

import java.util.List;
import java.util.Set;

/** Only an explicit share and confirmation can stage a channel as a teaching source. */
public final class TeachChannel extends Activity {
  static final String PREFS = "youtube_teaching";

  static String source(Uri uri) {
    if (uri == null || !"https".equals(uri.getScheme()) || uri.getUserInfo() != null
        || uri.getPort() != -1 || !Set.of("youtube.com", "www.youtube.com", "m.youtube.com").contains(
            uri.getHost() == null ? "" : uri.getHost())) return "";
    List<String> path = uri.getPathSegments();
    if (path.size() == 2 && path.get(0).equals("channel") && path.get(1).matches("UC[A-Za-z0-9_-]{22}"))
      return path.get(1);
    if (path.size() == 1 && path.get(0).matches("@[\\p{L}\\p{M}\\p{N}_.·-]{1,100}"))
      return path.get(0);
    return "";
  }

  @Override protected void onCreate(Bundle state) {
    super.onCreate(state);
    Intent intent = getIntent();
    String ref = "";
    try {
      String shared = intent.getStringExtra(Intent.EXTRA_TEXT);
      if (Intent.ACTION_SEND.equals(intent.getAction()) && "text/plain".equals(intent.getType()) && shared != null)
        ref = source(Uri.parse(shared.trim()));
    } catch (RuntimeException malformedShare) {
      ref = "";
    }
    final String channel = ref;
    var dialog = new AlertDialog.Builder(this).setTitle("Teach Sangi a YouTube channel")
        .setOnCancelListener(d -> finish());
    if (channel.isEmpty()) {
      dialog.setMessage("In YouTube, open the channel page and share its link here.")
          .setPositiveButton("Done", (d, which) -> finish());
    } else {
      dialog.setMessage("Use " + channel + "? Then tell Sangi, “Remember this shared channel as my morning programme.”")
          .setNegativeButton("Cancel", (d, which) -> finish())
          .setPositiveButton("Use channel", (d, which) -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString("source", channel).apply();
            finish();
          });
    }
    dialog.show();
  }
}
