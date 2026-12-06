package in.sanghi.ride;

import android.app.SearchManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Operates only the focused YouTube application window during an explicit voice request. */
final class YoutubePlayback {
  static final String PACKAGE = BuildConfig.YOUTUBE_PACKAGE;
  private final Handler main = new Handler(Looper.getMainLooper());
  private int generation;
  private String previousSearch = "";
  private List<String> previousTitles = List.of();
  private static final int CLICK = AccessibilityNodeInfo.ACTION_CLICK;

  void cancel() { generation++; previousSearch = ""; previousTitles = List.of(); }

  void execute(JSONObject args, RideFlow.Reply reply) {
    String action = args.optString("action");
    if (action.equals("choose")) generation++;
    else cancel();
    String query = args.optString("query").trim();
    boolean search = action.equals("play") || action.equals("search");
    var service = RideAccess.current;
    if (service == null) {
      reply.send(failure("accessibility"));
      return;
    }
    if (search) {
      if (query.isEmpty() || query.length() > 200) {
        reply.send(failure("unverified"));
        return;
      }
      var current = root();
      if (current != null) {
        var visible = new View(current);
        if (visible.showsQuery(query) && !visible.results().isEmpty()) {
          // Reopening the same results would replace the window under the pending click.
          new Request(generation, action, query, reply).run();
          return;
        }
      }
      Intent find = new Intent(Intent.ACTION_SEARCH).setPackage(PACKAGE)
          .putExtra(SearchManager.QUERY, query).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
      try {
        service.startActivity(find);
      } catch (ActivityNotFoundException unsupported) {
        Uri results = new Uri.Builder().scheme("https").authority("www.youtube.com").path("/results")
            .appendQueryParameter("search_query", query).build();
        try {
          service.startActivity(new Intent(Intent.ACTION_VIEW, results).setPackage(PACKAGE)
              .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP));
        } catch (ActivityNotFoundException | SecurityException missing) {
          reply.send(failure("unavailable"));
          return;
        }
      } catch (SecurityException denied) {
        reply.send(failure("unavailable"));
        return;
      }
    }
    if (action.equals("choose")) {
      int number = args.optInt("number", 0);
      if (number <= 0 || number > previousTitles.size()) {
        reply.send(failure("unverified")); return;
      }
      var request = new Request(generation, action, previousSearch, reply);
      request.chosen = previousTitles.get(number - 1);
      request.run();
    } else new Request(generation, action, query, reply).run();
  }

  static JSONObject failure(String reason) {
    return RideFlow.json("ok", false, "state", "youtube_unverified", "reason", reason);
  }

  static AccessibilityNodeInfo root() {
    var service = RideAccess.current;
    if (service == null) return null;
    for (var window : service.getWindows()) {
      if (window.getType() != AccessibilityWindowInfo.TYPE_APPLICATION || !window.isActive() || !window.isFocused()) continue;
      var n = window.getRoot();
      if (n != null && n.refresh() && n.isVisibleToUser() && PACKAGE.contentEquals(n.getPackageName())) return n;
    }
    return null;
  }

  static boolean click(AccessibilityNodeInfo n) {
    var active = root();
    return n != null && active != null && n.getWindowId() == active.getWindowId() && n.refresh()
        && n.isVisibleToUser() && n.isEnabled() && n.isClickable()
        && PACKAGE.contentEquals(n.getPackageName()) && n.performAction(CLICK);
  }

  static String id(AccessibilityNodeInfo n) {
    String name = RideAccess.str(n.getViewIdResourceName());
    int slash = name.indexOf('/');
    return slash < 0 ? "" : name.substring(slash + 1);
  }

  static String label(AccessibilityNodeInfo n) { return RideAccess.Screen.own(n); }
  static String normalized(String s) { return RideAccess.norm(s); }

  private record Position(String source, double value) {}

  private static final class View {
    final List<AccessibilityNodeInfo> nodes = new ArrayList<>();
    View(AccessibilityNodeInfo node) { visit(node, 0); }
    void visit(AccessibilityNodeInfo node, int depth) {
      if (node == null || depth > 48 || nodes.size() >= 540 || !node.isVisibleToUser() || node.isPassword()) return;
      nodes.add(node);
      for (int i = 0; i < node.getChildCount(); i++) visit(node.getChild(i), depth + 1);
    }
    boolean showsQuery(String query) {
      for (var n : nodes) {
        String text = normalized(label(n));
        if ((id(n).contains("search") || n.isEditable() || id(n).equals("toolbar_title"))
            && text.equals(normalized(query))) return true;
      }
      return false;
    }
    boolean hasAd(AccessibilityNodeInfo row, int depth) {
      if (row == null || depth > 5 || !row.isVisibleToUser()) return false;
      if (id(row).matches("ad_badge|ad_attribution|promoted_badge")
          || label(row).matches("(?iu)^(ad|sponsored|promoted|विज्ञापन|प्रायोजित)(?:$|[ ·,:].*)")) return true;
      for (int i = 0; i < row.getChildCount(); i++) if (hasAd(row.getChild(i), depth + 1)) return true;
      return false;
    }
    LinkedHashMap<String, AccessibilityNodeInfo> results() {
      var rows = new LinkedHashMap<String, AccessibilityNodeInfo>();
      for (var node : nodes) {
        if (rows.size() == 4) break;
        String text = label(node);
        String title = "";
        boolean metadata = false;
        if (id(node).matches("video_title|video_name|title")) title = text;
        else {
          var match = java.util.regex.Pattern.compile("(?iu)^(.{1,300}?)\\s+[-·]\\s+.*(?:go to channel|"
              + "\\d+ (?:minutes?|seconds?|hours?)|\\d+ views).*").matcher(text);
          if (match.matches()) { title = match.group(1); metadata = true; }
        }
        if (title.isBlank() || title.length() > 300) continue;
        var row = node;
        for (int i = 0; row != null && i < 5; i++, row = row.getParent()) {
          if (!row.isClickable() || !row.isEnabled()) continue;
          // A generic title can also be a channel, playlist, store or navigation item.
          boolean video = metadata || id(node).equals("video_title") || id(node).equals("video_name")
              || id(row).matches("video_result|video_item|video_renderer")
              || label(row).matches("(?isu).*(go to channel|\\d+ (minutes?|seconds?|hours?)|\\d+ views).*");
          if (video && !hasAd(row, 0)) rows.putIfAbsent(title, row);
          break;
        }
      }
      return rows;
    }
    String playerTitle() {
      for (var n : nodes) {
        if (id(n).matches("player_video_title|player_title|watch_title|miniplayer_title|current_video_title")) {
          String title = label(n);
          if (!title.isBlank() && title.length() <= 300) return title;
        }
        if (id(n).matches("video_title|title")) {
          var parent = n.getParent();
          for (int d = 0; parent != null && d < 6; parent = parent.getParent(), d++) {
            if (id(parent).matches("watch_metadata.*|player_overlays|player_overlay|video_title_container|"
                + "miniplayer.*|slim_video_information_renderer.*")) {
              String title = label(n);
              if (!title.isBlank() && title.length() <= 300) return title;
            }
          }
        }
      }
      return "";
    }
    AccessibilityNodeInfo control(String which) {
      String expression = switch (which) {
        case "pause" -> "pause(?: video)?|रोकें|पॉज़(?: करें)?";
        case "resume" -> "play(?: video)?|resume(?: video)?|चलाएँ|चलाएं|प्ले(?: करें)?";
        case "next" -> "next(?: video)?|अगला(?: वीडियो)?";
        case "previous" -> "previous(?: video)?|पिछला(?: वीडियो)?";
        default -> "(?!)";
      };
      for (var n : nodes) {
        if (n.isClickable() && n.isEnabled() && label(n).matches("(?iu)(?:" + expression + ")")
            && (id(n).isEmpty() || id(n).matches(".*(?:player|play_pause|play_button|next_button|previous_button).*"))) return n;
      }
      return null;
    }
    AccessibilityNodeInfo overlay() {
      for (var n : nodes)
        if (n.isClickable() && (id(n).matches("player_touch_area|watch_player|accessibility_touch_capture")
            || label(n).equalsIgnoreCase("Player"))) return n;
      return null;
    }
    boolean advertising() {
      for (var n : nodes) if (id(n).matches("ad_progress_text|ad_countdown|skip_ad_button|ad_badge_text")
          || label(n).matches("(?iu)(?:skip ad(?:s)?|ad [0-9]+ of [0-9]+|विज्ञापन छोड़ें)")) return true;
      return false;
    }
    Position position() {
      for (var n : nodes) {
        String resource = id(n);
        if (resource.matches("player_current_time|current_time|time_elapsed|elapsed_time")) {
          String t = label(n);
          if (t.matches("(?:[0-9]{1,3}:)?[0-9]{1,3}:[0-9]{2}")) {
            long sec = 0;
            for (String field : t.split(":")) sec = sec * 60 + Long.parseLong(field);
            return new Position("seconds", sec);
          }
        }
        String description = RideAccess.str(n.getContentDescription());
        var elapsed = java.util.regex.Pattern.compile("^(\\d{1,3}:\\d{2}(?::\\d{2})?) (?:of|/) \\d.*$").matcher(description);
        if (n.getRangeInfo() != null && elapsed.matches()) {
          long sec = 0;
          for (String field : elapsed.group(1).split(":")) sec = sec * 60 + Long.parseLong(field);
          return new Position("seconds", sec);
        }
      }
      // Some YouTube versions expose just the scrubber range to TalkBack.
      for (var n : nodes) {
        var range = n.getRangeInfo();
        if (range != null && id(n).matches("time_bar|timebar|seek_bar|player_progress_bar|player_scrubber")
            && range.getMax() > range.getMin()) return new Position(id(n) + ":" + range.getMax(), range.getCurrent());
      }
      return null;
    }
  }

  private final class Request implements Runnable {
    final int token;
    final String action, query;
    final RideFlow.Reply reply;
    final long deadline = SystemClock.elapsedRealtime() + 13500;
    String chosen = "", before = "", observedTitle = "";
    boolean operated, revealed;
    Position lastPosition;
    Request(int token, String action, String query, RideFlow.Reply reply) {
      this.token = token; this.action = action; this.query = query; this.reply = reply;
    }
    public void run() {
      if (token != generation) return;
      try {
        var foreground = root();
        var view = foreground == null ? null : new View(foreground);
        if (view != null && step(view)) return;
        if (SystemClock.elapsedRealtime() >= deadline) {
          String title = view == null || view.advertising() ? "" : view.playerTitle();
          boolean verifiedTitle = !title.isEmpty() && title.equals(observedTitle)
              && (chosen.isEmpty() || normalized(chosen).equals(normalized(title)));
          boolean openResult = action.equals("status") || (action.equals("play") || action.equals("choose")) && operated
              || (action.equals("next") || action.equals("previous")) && operated && !title.equals(before);
          if (verifiedTitle && openResult) reply.send(RideFlow.json("ok", true, "state", "video_opened", "title", title));
          else reply.send(failure("unverified"));
          return;
        }
        main.postDelayed(this, 260);
      } catch (RuntimeException stale) {
        reply.send(failure("unverified"));
      }
    }
    boolean step(View view) {
      if (action.equals("search") || (action.equals("play") || action.equals("choose")) && !operated) {
        if (!view.showsQuery(query)) return false;
        var rows = view.results();
        if (rows.isEmpty()) return false;
        if (action.equals("search")) {
          previousSearch = query;
          previousTitles = new ArrayList<>(rows.keySet());
          reply.send(RideFlow.json("ok", true, "state", "search_results", "titles", new JSONArray(rows.keySet())));
          return true;
        }
        if (action.equals("choose")) {
          if (!previousTitles.equals(new ArrayList<>(rows.keySet()))) {
            reply.send(failure("unverified")); return true;
          }
          previousTitles = List.of();
          previousSearch = "";
        } else chosen = rows.keySet().iterator().next();
        if (!click(rows.get(chosen))) { reply.send(failure("unverified")); return true; }
        operated = true;
        return false;
      }
      String title = view.playerTitle();
      if (title.isEmpty() || view.advertising()) return false;
      if (!chosen.isEmpty() && !normalized(chosen).equals(normalized(title))) return false;
      if (!title.equals(observedTitle)) { lastPosition = null; observedTitle = title; }
      boolean paused = view.control("resume") != null;
      boolean pauseVisible = view.control("pause") != null;
      if (!operated && !action.equals("status")) {
        if (action.equals("pause") && paused) return receipt("paused", title);
        if (!(action.equals("resume") && pauseVisible)) {
          var button = view.control(action);
          if (button == null) {
            if (!revealed) revealed = click(view.overlay());
            return false;
          }
          before = title;
          if (!click(button)) { reply.send(failure("control_unavailable")); return true; }
        }
        operated = true;
        return false;
      }
      if ((action.equals("next") || action.equals("previous")) && before.equals(title)) return false;
      if (paused && (action.equals("pause") || action.equals("status"))) return receipt("paused", title);
      if (!revealed && !paused && !pauseVisible) revealed = click(view.overlay());
      var position = view.position();
      if (pauseVisible && position != null && lastPosition != null && position.source().equals(lastPosition.source())
          && position.value() > lastPosition.value() && !action.equals("pause")) return receipt("playing", title);
      lastPosition = position;
      return false;
    }
    boolean receipt(String state, String title) {
      reply.send(RideFlow.json("ok", true, "state", state, "title", title));
      return true;
    }
  }
}
