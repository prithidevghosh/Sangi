package in.sanghi.ride;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.widget.*;

public final class Home extends Activity {
  static final String OPEN_SETTINGS = "in.sanghi.ride.OPEN_SETTINGS";
  static final String OPEN_ACCESS = "in.sanghi.ride.OPEN_ACCESS";

  boolean openedForControls() {
    return OPEN_SETTINGS.equals(getIntent().getAction())
        || OPEN_ACCESS.equals(getIntent().getAction());
  }

  static final int INK = 0xff293d64, PAPER = 0xfffaf4e8, MUTED = 0xff525b64, RULE = 0xffc9c1af;
  private TextView status, details, button, setup;
  private Typeface serif;
  private final Handler ui = new Handler(Looper.getMainLooper());
  private final Runnable repaint =
      new Runnable() {
        public void run() {
          refresh();
          ui.postDelayed(this, 500);
        }
      };

  int dp(float n) {
    return Math.round(n * getResources().getDisplayMetrics().density);
  }

  GradientDrawable box(int color, int radius, int outline) {
    var d = new GradientDrawable();
    d.setColor(color);
    d.setCornerRadius(dp(radius));
    if (outline != 0) d.setStroke(dp(1), outline);
    return d;
  }

  TextView label(String text, int size, int color) {
    TextView t = new TextView(this);
    t.setText(text);
    t.setTextSize(size);
    t.setTextColor(color);
    t.setIncludeFontPadding(false);
    return t;
  }

  void gap(LinearLayout l, int n) {
    l.addView(new Space(this), 1, dp(n));
  }

  LinearLayout column() {
    var l = new LinearLayout(this);
    l.setOrientation(LinearLayout.VERTICAL);
    return l;
  }

  public void onCreate(Bundle b) {
    super.onCreate(b);
    getSharedPreferences("vault", 0).edit().clear().apply();
    serif = Typeface.createFromAsset(getAssets(), "type/InstrumentSerif-Regular.ttf");
    ScrollView scroll = new ScrollView(this);
    scroll.setFillViewport(true);
    scroll.setBackgroundColor(PAPER);
    LinearLayout page = column();
    page.setPadding(dp(24), dp(20), dp(24), dp(22));
    scroll.addView(page);
    setContentView(scroll);
    LinearLayout bar = new LinearLayout(this);
    bar.setGravity(Gravity.CENTER_VERTICAL);
    page.addView(bar);
    TextView word = label("Sanghi", 38, INK);
    word.setTypeface(serif);
    bar.addView(word, new LinearLayout.LayoutParams(0, -2, 1));
    setup = label("Settings", 16, INK);
    setup.setGravity(Gravity.CENTER);
    setup.setPadding(dp(16), 0, dp(16), 0);
    setup.setBackground(box(PAPER, 28, RULE));
    setup.setOnClickListener(v -> settings());
    bar.addView(setup, -2, dp(48));
    gap(page, 18);
    View rule = new View(this);
    rule.setBackgroundColor(RULE);
    page.addView(rule, -1, dp(1));
    gap(page, 24);
    TextView headline = label("Where to?", 59, INK);
    headline.setTypeface(serif);
    page.addView(headline);
    gap(page, 8);
    page.addView(
        label("Tell me where you’d like to go. Speak in the language you use at home.", 20, MUTED));
    gap(page, 22);
    LinearLayout ticket = column();
    ticket.setBackground(box(0xfff6efdf, 18, RULE));
    ticket.setClipToOutline(true);
    page.addView(ticket);
    RoutePrint map = new RoutePrint(this);
    ticket.addView(map, -1, dp(145));
    LinearLayout body = column();
    body.setPadding(dp(18), dp(15), dp(18), dp(16));
    ticket.addView(body);
    TextView title = label("Your Uber ride", 27, INK);
    title.setTypeface(serif);
    body.addView(title);
    gap(body, 6);
    details = label("", 16, MUTED);
    body.addView(details);
    page.addView(new Space(this), new LinearLayout.LayoutParams(1, dp(22), 1));
    status = label("", 16, MUTED);
    status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    page.addView(status);
    gap(page, 10);
    button = label("Talk to Sanghi", 22, PAPER);
    button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
    button.setGravity(Gravity.CENTER);
    button.setBackground(box(INK, 34, 0));
    button.setOnClickListener(
        v -> {
          if (Voice.active != null) stopService(new Intent(this, Voice.class));
          else begin();
        });
    page.addView(button, -1, dp(64));
    if (OPEN_SETTINGS.equals(getIntent().getAction())) settings();
    else if (OPEN_ACCESS.equals(getIntent().getAction())) access();
  }

  void refresh() {
    var prefs = getSharedPreferences("ride", 0);
    String msg =
        prefs.getString("message", "Say an address or a landmark. I’ll read out Uber’s matches.");
    if (!msg.contentEquals(details.getText())) details.setText(msg);
    String state = Voice.active != null ? Voice.active.caption : "Ready when you are";
    if (!state.contentEquals(status.getText())) status.setText(state);
    String action = Voice.active == null ? "Talk to Sanghi" : "End voice session";
    if (!action.contentEquals(button.getText())) button.setText(action);
  }

  void begin() {
    if (RideAccess.current == null) {
      access();
      return;
    }
    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
        != PackageManager.PERMISSION_GRANTED) {
      requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, 12);
      return;
    }
    startForegroundService(new Intent(this, Voice.class));
  }

  public void onRequestPermissionsResult(int code, String[] p, int[] r) {
    super.onRequestPermissionsResult(code, p, r);
    if (code == 12 && r.length > 0 && r[0] == 0) begin();
  }

  void access() {
    var notice =
        new AlertDialog.Builder(this)
            .setTitle("Let Sanghi help inside Uber")
            .setMessage(
                getString(R.string.disclosure)
                    + " Enable Sanghi ride assistance, then return here.")
            .setPositiveButton(
                "Open settings",
                (d, w) -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)))
            .setNegativeButton("Later", null)
            .show();
    if (openedForControls()) notice.setOnDismissListener(d -> finish());
  }

  void settings() {
    LinearLayout l = column();
    l.setPadding(dp(22), dp(12), dp(22), 0);
    l.addView(
        label(
            "Sanghi connects to its voice server when you tap Talk. The microphone stays active"
                + " while you use Uber.",
            16,
            MUTED));
    gap(l, 12);
    Button perm = new Button(this);
    perm.setAllCaps(false);
    perm.setText("Ride accessibility settings");
    l.addView(perm);
    var clear = new Button(this);
    clear.setAllCaps(false);
    clear.setText("Review previous booking");
    l.addView(clear);
    clear.setOnClickListener(v -> reviewCheckpoint());
    var shown =
        new AlertDialog.Builder(this)
            .setTitle("Sanghi settings")
            .setView(l)
            .setNegativeButton("Close", null)
            .create();
    if (openedForControls()) shown.setOnDismissListener(d -> finish());
    shown.show();
    shown.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    perm.setOnClickListener(
        v -> {
          shown.setOnDismissListener(null);
          shown.dismiss();
          access();
        });
  }

  void reviewCheckpoint() {
    if (Voice.active != null) {
      Toast.makeText(this, "End the voice session and check Uber first.", Toast.LENGTH_LONG).show();
      return;
    }
    Backend.http
        .dispatcher()
        .executorService()
        .execute(
            () -> {
              try {
                var checkpoint = Backend.request("GET", "/v1/ride", null);
                String operation =
                    checkpoint.isNull("pending_operation")
                        ? ""
                        : checkpoint.getString("pending_operation");
                runOnUiThread(
                    () -> {
                      if (isFinishing() || isDestroyed()) return;
                      new AlertDialog.Builder(this)
                          .setTitle("Have you checked Uber?")
                          .setMessage(
                              "Only allow a new request after checking your previous ride in Uber.")
                          .setNegativeButton("Keep checkpoint", null)
                          .setPositiveButton(
                              "Checked · allow new ride",
                              (d, w) ->
                                  Backend.http
                                      .dispatcher()
                                      .executorService()
                                      .execute(
                                          () -> {
                                            try {
                                              if (!operation.isEmpty())
                                                Backend.request(
                                                    "POST",
                                                    "/v1/ride/reconcile",
                                                    RideFlow.json(
                                                        "checked_uber",
                                                        true,
                                                        "operation",
                                                        operation));
                                              getSharedPreferences("ride", 0)
                                                  .edit()
                                                  .remove("pending")
                                                  .putString("message", "Ready for a new ride.")
                                                  .commit();
                                              runOnUiThread(this::refresh);
                                            } catch (Exception ex) {
                                              checkpointError();
                                            }
                                          }))
                          .show();
                    });
              } catch (Exception ex) {
                checkpointError();
              }
            });
  }

  void checkpointError() {
    runOnUiThread(
        () ->
            Toast.makeText(
                    this,
                    "Couldn’t verify the checkpoint. Check the server connection.",
                    Toast.LENGTH_LONG)
                .show());
  }

  protected void onResume() {
    super.onResume();
    ui.post(repaint);
  }

  protected void onPause() {
    ui.removeCallbacks(repaint);
    super.onPause();
  }
}
