package in.sanghi.ride;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.json.JSONObject;

/** A user-requested check in one saved contact's WhatsApp conversation. */
final class TrustedWhatsApp {
  static final String PACKAGE = BuildConfig.WHATSAPP_PACKAGE;
  static final String PREFS = "trusted_whatsapp";
  private static final long OPEN_TIMEOUT_MS = 20000;
  private static final Handler main = new Handler(Looper.getMainLooper());
  private static boolean scheduled;

  static SharedPreferences prefs(Context context) {
    return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
  }

  static String state(Context c) { return prefs(c).getString("state", "idle"); }

  static String message(String name, String question, String reference) {
    return "Hi " + name + ", the user asked me to check this with you: " + question
        + "\nPlease reply here with yes, no, or your own answer.\nSent by Sangi · " + reference;
  }

  static Intent chatIntent(String phone, String text) {
    if (phone.isEmpty()) {
      if (text.isEmpty()) return new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage(PACKAGE);
      return new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text).setPackage(PACKAGE);
    }
    Uri.Builder url = new Uri.Builder().scheme("https").authority("wa.me").appendPath(phone.substring(1));
    if (!text.isEmpty()) url.appendQueryParameter("text", text);
    return new Intent(Intent.ACTION_VIEW, url.build()).setPackage(PACKAGE);
  }

  static boolean unresolved(String state) {
    return state.equals("composing") || state.equals("checking_send") || state.equals("waiting") || state.equals("other_reply");
  }

  static boolean begin(Context c, String question) {
    var p = prefs(c);
    String phone = p.getString("phone", ""), name = p.getString("name", "");
    if (!FamilySharing.linked(c) || unresolved(state(c)) || RideAccess.current == null || name.isEmpty()
        || !phone.isEmpty() && !phone.matches("\\+[1-9][0-9]{6,14}") || question.isBlank()) return false;
    String body = message(name, question, UUID.randomUUID().toString().substring(0, 8));
    if (!p.edit().putString("body", body).putString("state", "composing").remove("reply")
        .putLong("started", System.currentTimeMillis()).commit()) return false;
    try {
      c.startActivity(chatIntent(phone, body));
      schedule(c);
      return true;
    } catch (android.content.ActivityNotFoundException | SecurityException e) {
      p.edit().putString("state", "unavailable").commit();
      return false;
    }
  }

  static void schedule(Context c) {
    if (!FamilySharing.linked(c) || scheduled || !unresolved(state(c))) return;
    scheduled = true;
    Context app = c.getApplicationContext();
    main.postDelayed(() -> {
      scheduled = false;
      observe(app);
      // Poll while the compose screen is opening. Waiting for replies is event-driven.
      if ("composing".equals(state(app))) schedule(app);
    }, 250);
  }

  private static AccessibilityNodeInfo visible(AccessibilityNodeInfo root, String id) {
    if (root == null) return null;
    for (var n : root.findAccessibilityNodeInfosByViewId(PACKAGE + ":id/" + id))
      if (n.isVisibleToUser()) return n;
    return null;
  }

  private static String text(AccessibilityNodeInfo n) {
    return n == null || n.getText() == null ? "" : n.getText().toString();
  }

  private static String chatTitle(AccessibilityNodeInfo root) {
    String title = text(visible(root, "conversation_contact_name"));
    if (title.isEmpty()) title = text(visible(root, "conversation_contact"));
    return title;
  }

  private static boolean correctChat(AccessibilityNodeInfo root, SharedPreferences prefs) {
    String title = chatTitle(root);
    return !title.isEmpty() && (title.equals(prefs.getString("name", ""))
        || title.replaceAll("[ ()-]", "").equals(prefs.getString("phone", "")));
  }

  private static boolean matchesDraft(AccessibilityNodeInfo root, SharedPreferences prefs, boolean picker, String body) {
    if (root == null) return false;
    if (picker) return prefs.getString("name", "").equals(text(visible(root, "recipients")))
        && body.equals(text(visible(root, "link_message_text_entry")));
    return correctChat(root, prefs) && body.equals(text(visible(root, "entry")));
  }

  static void observe(Context context) {
    if (!FamilySharing.linked(context)) return;
    var p = prefs(context);
    String state = state(context), body = p.getString("body", "");
    if (body.isEmpty() || !unresolved(state)) return;
    long age = System.currentTimeMillis() - p.getLong("started", 0);
    var service = RideAccess.current;
    if (service == null) return;
    var root = service.foregroundRoot(PACKAGE);
    // Once the share picker displays our exact draft, let the user take their time selecting a contact.
    boolean choosing = root != null && p.getString("phone", "").isEmpty()
        && (visible(root, "contact_list") != null || body.equals(text(visible(root, "link_message_text_entry"))));
    if (state.equals("composing") && !choosing && (age < 0 || age > OPEN_TIMEOUT_MS)) {
      p.edit().putString("state", "draft_timeout").commit();
      return;
    }
    if (state.equals("composing")) {
      boolean picker = p.getString("phone", "").isEmpty();
      if (!matchesDraft(root, p, picker, body)) return;
      var fresh = service.foregroundRoot(PACKAGE);
      if (!matchesDraft(fresh, p, picker, body) || fresh.getWindowId() != root.getWindowId()) return;
      var send = visible(fresh, "send");
      if (send == null || !send.isClickable() || !send.isEnabled()) return;
      // Persist before the click. A relaunch or duplicate event can only look for the sent bubble.
      if (!p.edit().putString("state", "checking_send").commit()) return;
      send.performAction(AccessibilityNodeInfo.ACTION_CLICK);
      return;
    }
    if (!correctChat(root, p)) return;
    List<Bubble> bubbles = visibleBubbles(context, root);
    int sent = -1;
    for (int i=0; i<bubbles.size(); i++) if (bubbles.get(i).outgoing && body.equals(bubbles.get(i).text)) sent = i;
    if (sent < 0) return;
    if (state.equals("checking_send")) {
      p.edit().putString("state", "waiting").apply();
      FamilyEvent.record(context, "message", "trusted_sent");
    }
    for (int i = bubbles.size() - 1; i > sent; i--) {
      var next = bubbles.get(i);
      if (next.outgoing || next.text.isBlank()) continue;
      String answer = next.text.length() > 500 ? next.text.substring(0,500) : next.text;
      FamilyEvent.record(context, "message", "trusted_reply");
      p.edit().putString("state", classify(answer)).putString("reply", answer).commit();
      return;
    }
  }

  static String latestIncoming(Context context, AccessibilityNodeInfo root) {
    var bubbles = visibleBubbles(context, root);
    for (int i = bubbles.size() - 1; i >= 0; i--) {
      var bubble = bubbles.get(i);
      if (!bubble.outgoing) return bubble.text;
    }
    return "";
  }

  private static List<Bubble> visibleBubbles(Context context, AccessibilityNodeInfo root) {
    List<Bubble> bubbles = new ArrayList<>();
    for (var node : root.findAccessibilityNodeInfosByViewId(PACKAGE + ":id/message_text")) {
      if (!node.isVisibleToUser()) continue;
      // WhatsApp's conversation rows have a date and, on our side, a delivery-status glyph.
      var row = node.getParent();
      while (row != null && !row.isScrollable()) {
        if (row.findAccessibilityNodeInfosByViewId(PACKAGE + ":id/message_text").size() != 1) break;
        if (visible(row, "date") != null) {
          boolean outgoing = visible(row, "status") != null;
          // The row's parent can carry the status glyph as a sibling of the text container.
          var outer = row.getParent();
          if (outer != null && outer.findAccessibilityNodeInfosByViewId(PACKAGE + ":id/message_text").size() == 1)
            outgoing |= visible(outer, "status") != null;
          android.graphics.Rect bounds = new android.graphics.Rect(), window = new android.graphics.Rect();
          row.getBoundsInScreen(bounds);
          root.getBoundsInScreen(window);
          // Only a bubble anchored to the incoming side can count as a reply.
          int left = bounds.left - window.left, right = window.right - bounds.right;
          boolean rtl = context.getResources().getConfiguration().getLayoutDirection() == android.view.View.LAYOUT_DIRECTION_RTL;
          boolean incoming = !outgoing && (rtl ? left > right : right > left);
          if (incoming || outgoing) bubbles.add(new Bubble(text(node), outgoing));
          break;
        }
        row = row.getParent();
      }
    }
    return bubbles;
  }

  private static final class Bubble {
    final String text;
    final boolean outgoing;
    Bubble(String text, boolean outgoing) { this.text = text; this.outgoing = outgoing; }
  }

  static String classify(String reply) {
    String words = reply.trim().toLowerCase(Locale.ROOT).replace('’', '\'').replaceAll("[.,!]+", "")
        .replaceAll("\\s+", " ");
    return switch (words) {
      case "yes", "i have sent this", "yes i sent it", "yes i sent this", "yes i have sent this", "yes i have sent it" -> "yes";
      case "no", "no i didn't send it", "no i did not send it", "no i didn't send this" -> "no";
      default -> "other_reply";
    };
  }

  static String description(String state) {
    return switch (state) {
      case "composing" -> "Opening the saved WhatsApp chat.";
      case "checking_send" -> "I tried to send the question. Open the chat so I can check whether it appeared.";
      case "waiting" -> "I saw the question in the chat. I’m waiting for a reply.";
      case "yes" -> "The contact replied yes to this question.";
      case "no" -> "The contact replied no to this question.";
      case "other_reply" -> "The contact replied. Open the check to read their words.";
      case "unavailable" -> "WhatsApp could not be opened.";
      case "draft_timeout" -> "I couldn’t verify the chat and draft. Check WhatsApp before trying again.";
      default -> "There is no current WhatsApp check.";
    };
  }

  static JSONObject status(Context c) {
    String state = state(c);
    return RideFlow.json("ok", true, "state", state, "message", description(state));
  }
}
