package in.sanghi.ride;

import android.content.Intent;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.view.*;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.*;
import java.util.ArrayList;

/** Two taps select one bubble. The selection layer absorbs the tap, including taps on URLs. */
final class WhatsAppSelector {
  private final RideAccess service;
  private final WindowManager windows;
  private final Handler main = new Handler(Looper.getMainLooper());
  private boolean scheduled;
  private final Runnable update = () -> { scheduled = false; sync(); };
  private View overlay;
  private boolean selecting;
  private int chatWindow;
  private String title;
  private final ArrayList<Bubble> snapshot = new ArrayList<>();
  private static final String PREFIX = TrustedWhatsApp.PACKAGE + ":id/";

  WhatsAppSelector(RideAccess service) {
    this.service = service;
    windows = service.getSystemService(WindowManager.class);
  }

  void refresh() { schedule(80); }

  private void schedule(int delay) {
    if (scheduled) return;
    scheduled = true;
    main.postDelayed(update, delay);
  }

  private String chat(AccessibilityNodeInfo root) {
    if (root != null) for (var n : root.findAccessibilityNodeInfosByViewId(PREFIX + "conversation_contact_name"))
      if (n.isVisibleToUser() && n.getText() != null) return n.getText().toString();
    return "";
  }

  void close() {
    main.removeCallbacks(update);
    scheduled = false;
    if (overlay != null) windows.removeViewImmediate(overlay);
    overlay = null;
    selecting = false;
    snapshot.clear();
    title = null;
  }

  private void sync() {
    if (!FamilySharing.linked(service)) { close(); return; }
    var root = service.foregroundRoot(TrustedWhatsApp.PACKAGE);
    String current = chat(root);
    if (current.isEmpty()) { close(); return; }
    if (overlay != null && chatWindow == root.getWindowId() && current.equals(title)) {
      schedule(250);
      return;
    }
    close();
    chatWindow = root.getWindowId();
    title = current;
    var button = new ImageButton(service);
    var circle = new android.graphics.drawable.GradientDrawable();
    circle.setShape(android.graphics.drawable.GradientDrawable.OVAL);
    circle.setColor(0xff273679);
    int inset = dp(13);
    button.setPadding(inset, inset, inset, inset);
    button.setBackground(circle);
    button.setImageResource(R.drawable.dial_microphone);
    button.setContentDescription("Ask Sangi about the latest incoming message. Hold to choose a message.");
    button.setOnLongClickListener(v -> select());
    button.setOnClickListener(v -> {
      var fresh = service.foregroundRoot(TrustedWhatsApp.PACKAGE);
      if (fresh == null || fresh.getWindowId() != chatWindow || !chat(fresh).equals(title)) { refresh(); return; }
      String incoming = TrustedWhatsApp.latestIncoming(service, fresh);
      if (incoming.isBlank() || incoming.length() > 12000) { select(); return; }
      close();
      service.startActivity(new Intent(service, WhatsAppAssessment.class)
          .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("selected", incoming).putExtra("voice_check", true));
    });
    show(button, false);
  }

  private int dp(int size) { return Math.round(size * service.getResources().getDisplayMetrics().density); }

  private void show(View view, boolean full) {
    int size = full ? -1 : dp(56);
    var params = new WindowManager.LayoutParams(size, size,
        WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
    params.setTitle(full ? "Sangi message selection" : "Ask Sangi shortcut");
    params.gravity = full ? Gravity.FILL : Gravity.END | Gravity.CENTER_VERTICAL;
    if (!full) params.x = dp(6);
    overlay = view;
    windows.addView(view, params);
    // Dismiss when focus leaves this chat without subscribing to other apps’ text events.
    schedule(250);
  }

  boolean select() {
    var root = service.foregroundRoot(TrustedWhatsApp.PACKAGE);
    String current = chat(root);
    if (current.isEmpty()) return false;
    close();
    chatWindow = root.getWindowId();
    title = current;
    snapshot.addAll(bubbles(root));
    if (snapshot.isEmpty()) {
      Toast.makeText(service, "Scroll to a readable text message and try again.", Toast.LENGTH_LONG).show();
      refresh();
      return false;
    }
    selecting = true;
    var layer = new FrameLayout(service);
    layer.setBackgroundColor(0x19000000);
    var cancel = new Button(service);
    cancel.setText("Tap the message to check · Cancel");
    cancel.setAllCaps(false);
    cancel.setOnClickListener(v -> { close(); refresh(); });
    var actions = new LinearLayout(service);
    actions.setOrientation(LinearLayout.VERTICAL);
    actions.addView(cancel);
    if (!"idle".equals(TrustedWhatsApp.state(service))) {
      var reply = new Button(service);
      reply.setText("Check trusted contact reply");
      reply.setAllCaps(false);
      reply.setOnClickListener(v -> {
        close();
        service.startActivity(TrustedContactActivity.intent(service, "").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
      });
      actions.addView(reply);
    }
    layer.addView(actions, new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
    layer.setOnTouchListener((v,event) -> {
      if (event.getActionMasked() == MotionEvent.ACTION_UP)
        choose((int)event.getRawX(), (int)event.getRawY());
      return true;
    });
    show(layer, true);
    layer.announceForAccessibility("Tap the message you want Sangi to check.");
    return true;
  }

  private static final class Bubble {
    final Rect bounds = new Rect();
    final String text;
    Bubble(AccessibilityNodeInfo n) { n.getBoundsInScreen(bounds); text = n.getText().toString(); }
  }

  private ArrayList<Bubble> bubbles(AccessibilityNodeInfo root) {
    var list = new ArrayList<Bubble>();
    for (var n : root.findAccessibilityNodeInfosByViewId(PREFIX + "message_text"))
      if (n.isVisibleToUser() && n.getText() != null) list.add(new Bubble(n));
    return list;
  }

  private void choose(int x, int y) {
    if (!selecting) return;
    boolean fixture = TrustedWhatsApp.PACKAGE.equals("in.sanghi.fixture");
    var root = service.foregroundRoot(TrustedWhatsApp.PACKAGE);
    String selected = null;
    if (root != null && root.getWindowId() == chatWindow && title.equals(chat(root))) {
      for (var old : snapshot) if (old.bounds.contains(x, y))
        for (var now : bubbles(root)) if (now.bounds.equals(old.bounds) && now.text.equals(old.text)) selected = now.text;
    }
    if (fixture) android.util.Log.d("SangiSelector", "fixture tap " + x + "," + y + " window="
        + (root == null ? "missing" : root.getWindowId()) + " expected=" + chatWindow + " matched=" + (selected != null));
    close();
    if (selected == null || selected.isBlank() || selected.length() > 12000) {
      Toast.makeText(service, "I couldn’t select that text. Tap Ask Sangi to try again.", Toast.LENGTH_LONG).show();
      refresh();
      return;
    }
    service.startActivity(new Intent(service, WhatsAppAssessment.class)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("selected", selected));
  }
}
