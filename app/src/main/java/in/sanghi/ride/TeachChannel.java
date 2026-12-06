package in.sanghi.ride;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.net.Uri;

import java.util.List;
import java.util.Set;

/** Only an explicit share and confirmation can stage a channel as a teaching source. */
final class TeachChannel {
  static final String PREFS = "youtube_teaching";

  static String source(CharSequence selected) {
    if (selected == null || selected.length() > 2048) return "";
    String text = selected.toString().trim();
    if (!text.startsWith("https://") || text.codePoints().anyMatch(c -> Character.isWhitespace(c)
        || Character.isSpaceChar(c) || Character.isISOControl(c))) return "";
    Uri uri = Uri.parse(text);
    if (uri.getUserInfo() != null
        || uri.getPort() != -1 || !Set.of("youtube.com", "www.youtube.com", "m.youtube.com").contains(
            uri.getHost() == null ? "" : uri.getHost())) return "";
    List<String> path = uri.getPathSegments();
    if (path.size() == 2 && path.get(0).equals("channel") && path.get(1).matches("UC[A-Za-z0-9_-]{22}"))
      return path.get(1);
    if (path.size() == 1 && path.get(0).matches("@[\\p{L}\\p{M}\\p{N}_.·-]{1,100}"))
      return path.get(0);
    return "";
  }

  static void confirm(Activity activity, String channel) {
    new AlertDialog.Builder(activity).setTitle("Teach Sangi a YouTube channel")
        .setMessage("Use " + channel + "? Then tell Sangi, “Remember this shared channel as my morning programme.”")
        .setOnCancelListener(d -> activity.finish())
        .setNegativeButton("Cancel", (d, which) -> activity.finish())
        .setPositiveButton("Use channel", (d, which) -> {
          activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("source", channel).apply();
          FamilyEvent.record(activity, "youtube", "channel");
          activity.finish();
        }).show();
  }
}
