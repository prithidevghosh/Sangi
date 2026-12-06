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

  static final int INK = 0xff1e3251, PAPER = 0xfffff9ef, MUTED = 0xff485765, RULE = 0xffe5d9c7, APRICOT = 0xfffde2c2;
  private boolean inSettings;
  private TextView status, details, button, setup;
  private TextView callShortcut, callFooter;
  private VoiceWaveView wave;
  private ImageView dialIcon;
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
    getWindow().setStatusBarColor(APRICOT);
    getWindow().setNavigationBarColor(PAPER);
    if (OPEN_SETTINGS.equals(getIntent().getAction())) settings();
    else {
      showHome();
      if (OPEN_ACCESS.equals(getIntent().getAction())) access();
    }
  }

  TextView heading(String text, int size) {
    TextView view = label(text, size, INK);
    view.setTypeface(serif);
    view.setLetterSpacing(-.025f);
    view.setAccessibilityHeading(true);
    return view;
  }

  GradientDrawable panel(int radius) {
    GradientDrawable bg = box(PAPER, 0, 0);
    float r = dp(radius);
    bg.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});
    return bg;
  }

  void pad(View v, int left, int top, int right, int bottom) {
    v.setPadding(dp(left), dp(top), dp(right), dp(bottom));
  }

  ScrollView pageScroll() {
    ScrollView scroll = new ScrollView(this);
    scroll.setFillViewport(true);
    scroll.setVerticalScrollBarEnabled(false);
    scroll.setFitsSystemWindows(true);
    scroll.setBackgroundColor(APRICOT);
    return scroll;
  }

  void showHome() {
    inSettings = false;
    ScrollView homeScroll = pageScroll();
    LinearLayout page = column();
    LinearLayout pages = column();
    homeScroll.addView(pages);
    pages.addView(page);
    setContentView(homeScroll);
    LinearLayout bar = new LinearLayout(this);
    pad(bar, 24, 10, 24, 0);
    bar.setGravity(Gravity.CENTER_VERTICAL);
    page.addView(bar);
    bar.addView(heading("Sangi", 53), new LinearLayout.LayoutParams(0, -2, 1));
    setup = label("Settings", 16, INK);
    setup.setGravity(Gravity.CENTER);
    pad(setup, 15, 0, 15, 0);
    setup.setBackground(box(APRICOT, 24, 0xffccad8a));
    setup.setCompoundDrawablesWithIntrinsicBounds(R.drawable.settings_sliders, 0, 0, 0);
    setup.setCompoundDrawablePadding(dp(8));
    setup.setOnClickListener(v -> startActivity(new Intent(this, Home.class).setAction(OPEN_SETTINGS)));
    bar.addView(setup, -2, dp(48));
    FrameLayout gallery = new FrameLayout(this);
    page.addView(gallery, new LinearLayout.LayoutParams(-1, -2, 1));
    var display = getResources().getDisplayMetrics();
    int artSize = Math.min(dp(340), Math.min(display.widthPixels - dp(48), (int)(display.heightPixels * .36f)));
    for (int res : new int[]{R.drawable.sangi_radio, R.drawable.sangi_paper_edge}) {
      ImageView image = new ImageView(this);
      image.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
      image.setImageResource(res);
      image.setScaleType(ImageView.ScaleType.FIT_XY);
      gallery.addView(image, new FrameLayout.LayoutParams(artSize, artSize, Gravity.CENTER));
    }
    homeScroll.addOnLayoutChangeListener((v, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
      int viewport = bottom - top - v.getPaddingTop() - v.getPaddingBottom();
      if (page.getMinimumHeight() == viewport || viewport <= 0) return;
      page.setMinimumHeight(viewport);
      int side = Math.min(dp(340), Math.min(right - left - dp(48), (int)(viewport * .36)));
      for (int i = 0; i < gallery.getChildCount(); i++) {
        gallery.getChildAt(i).setLayoutParams(new FrameLayout.LayoutParams(side, side, Gravity.CENTER));
      }
    });
    LinearLayout controls = column();
    controls.setGravity(Gravity.CENTER_HORIZONTAL);
    controls.setBackground(panel(36));
    pad(controls, 20, 8, 20, 26);
    page.addView(controls, -1, -2);
    FrameLayout dial = new FrameLayout(this);
    dial.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
    wave = new VoiceWaveView(this);
    dial.addView(wave, new FrameLayout.LayoutParams(dp(160), dp(160), Gravity.CENTER));
    ImageView dialFace = new ImageView(this);
    dialFace.setImageResource(R.drawable.voice_dial);
    dial.addView(dialFace, new FrameLayout.LayoutParams(dp(118), dp(118), Gravity.CENTER));
    dialIcon = new ImageView(this);
    dial.addView(dialIcon, new FrameLayout.LayoutParams(dp(40), dp(49), Gravity.CENTER));
    dialIcon.setTranslationY(-dp(8));
    controls.addView(dial, -1, dp(144));
    button = heading("Talk to Sangi", 39);
    button.setAccessibilityHeading(false);
    button.setGravity(Gravity.CENTER);
    button.setOnClickListener(v -> {
      if (Voice.active == null) begin();
      else {
        Voice.active.live.endReason = "user_stop";
        stopService(new Intent(this, Voice.class));
      }
    });
    dial.setOnClickListener(v -> button.performClick());
    controls.addView(button, -1, -2);
    status = label("", 17, MUTED);
    status.setGravity(Gravity.CENTER);
    status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    gap(controls, 5);
    controls.addView(status, -1, -2);
    details = label("", 16, MUTED);
    details.setGravity(Gravity.CENTER);
    controls.addView(details, -1, -2);
    callShortcut = callCheckLink();
    controls.addView(callShortcut, -1, dp(48));
    callFooter = callCheckLink();
    callFooter.setBackgroundColor(PAPER);
    pages.addView(callFooter, -1, dp(48));
    refresh();
  }

  TextView callCheckLink() {
    TextView call = label("Check this call", 16, INK);
    call.setGravity(Gravity.CENTER);
    call.setOnClickListener(v -> startActivity(new Intent(this, CallCheckActivity.class)));
    return call;
  }

  void refresh() {
    if (inSettings) return;
    var prefs = getSharedPreferences("ride", 0);
    boolean talking = Voice.active != null;
    boolean callNeedsAttention = CallProtection.blocksPayment(this);
    callShortcut.setVisibility(callNeedsAttention ? View.VISIBLE : View.GONE);
    callFooter.setVisibility(callNeedsAttention ? View.GONE : View.VISIBLE);
    String msg = prefs.getString(talking || prefs.getBoolean("pending", false) ? "message" : "voiceNotice", "");
    if (!msg.contentEquals(details.getText())) details.setText(msg);
    details.setVisibility(msg.isEmpty() ? View.GONE : View.VISIBLE);
    String state = talking ? Voice.active.caption : needsInvite() ? "Enter your tester invite code to start talking." : "Tap the mic and speak in your language.";
    if (!state.contentEquals(status.getText())) status.setText(state);
    String action = talking ? "End conversation" : needsInvite() ? "Activate this phone" : "Talk to Sangi";
    if (!action.contentEquals(button.getText())) button.setText(action);
    wave.setVisibility(talking && android.animation.ValueAnimator.areAnimatorsEnabled() ? View.VISIBLE : View.INVISIBLE);
    dialIcon.setImageResource(talking ? R.drawable.dial_stop : R.drawable.dial_microphone);
    dialIcon.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
  }

  boolean needsInvite() {
    return BuildConfig.DEVICE_CREDENTIAL.isEmpty()
        && !getSharedPreferences("pilot", MODE_PRIVATE).getBoolean(BuildConfig.API_ORIGIN, false);
  }

  void activatePhone() {
    var input = new EditText(this);
    input.setSingleLine();
    input.setInputType(android.text.InputType.TYPE_CLASS_TEXT
        | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
    input.setHint("Invite code");
    var dialog = new AlertDialog.Builder(this)
        .setTitle("Activate this phone")
        .setView(input)
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Activate", null)
        .create();
    dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    dialog.show();
    var submit = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
    submit.setOnClickListener(v -> {
      String code = input.getText().toString().trim();
      if (code.length() < 16 || code.length() > 100) {
        input.setError("Enter the invite code you received.");
        return;
      }
      submit.setEnabled(false);
      Backend.http.dispatcher().executorService().execute(() -> {
        try {
          var result = Backend.request("POST", "/v1/activate", new org.json.JSONObject().put("code", code));
          if (!result.optBoolean("activated")) throw new java.io.IOException("Activation was not confirmed.");
          getSharedPreferences("pilot", MODE_PRIVATE).edit().putBoolean(BuildConfig.API_ORIGIN, true).apply();
          runOnUiThread(() -> {
            if (isFinishing() || isDestroyed()) return;
            dialog.dismiss();
            refresh();
          });
        } catch (Exception e) {
          runOnUiThread(() -> {
            if (isFinishing() || isDestroyed() || !dialog.isShowing()) return;
            input.setError(e instanceof java.io.IOException && e.getMessage() != null
                && e.getMessage().startsWith("This invitation") ? e.getMessage() : "Couldn’t activate. Check the code and your connection.");
            submit.setEnabled(true);
          });
        }
      });
    });
  }

  void begin() {
    if (needsInvite()) {
      activatePhone();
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
    if (code == 12 && r.length > 0) {
      if (r[0] == PackageManager.PERMISSION_GRANTED) begin();
      else Toast.makeText(this, "Allow microphone access in Android Settings so Sangi can hear you.", Toast.LENGTH_LONG).show();
    }
  }

  void access() {
    var notice =
        new AlertDialog.Builder(this)
            .setTitle("Let Sangi help in Uber and YouTube")
            .setMessage(
                getString(R.string.disclosure)
                    + " Enable Sangi ride assistance, then return here.")
            .setPositiveButton(
                "Open settings",
                (d, w) -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)))
            .setNegativeButton("Later", null)
            .show();
    if (OPEN_ACCESS.equals(getIntent().getAction())) notice.setOnDismissListener(d -> finish());
  }

  private TextView accessState, micState, preciseState, locationState;

  void settings() {
    inSettings = true;
    ScrollView settingsScroll = pageScroll();
    LinearLayout page = column();
    settingsScroll.addView(page);
    setContentView(settingsScroll);
    LinearLayout header = column();
    pad(header, 24, 10, 24, 22);
    page.addView(header);
    LinearLayout nav = new LinearLayout(this);
    nav.setGravity(Gravity.CENTER_VERTICAL);
    header.addView(nav);
    TextView back = label("‹  Back", 17, INK);
    back.setGravity(Gravity.CENTER_VERTICAL);
    back.setContentDescription("Back to Sangi");
    back.setOnClickListener(v -> finish());
    nav.addView(back, new LinearLayout.LayoutParams(0, dp(48), 1));
    nav.addView(heading("Sangi", 29));
    gap(header, 10);
    header.addView(heading("Settings", 53));
    LinearLayout body = column();
    body.setBackground(panel(32));
    pad(body, 20, 20, 20, 20);
    page.addView(body, new LinearLayout.LayoutParams(-1, -2, 1));
    LinearLayout card = column();
    pad(card, 19, 17, 19, 22);
    card.setBackground(box(0xff243d60, 22, 0));
    body.addView(card);
    LinearLayout row = new LinearLayout(this);
    row.setGravity(Gravity.CENTER_VERTICAL);
    card.addView(row);
    TextView title = heading("Ride assistance", 32);
    title.setTextColor(PAPER);
    row.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
    accessState = label("", 16, 0xfffff5d7);
    pad(accessState, 13, 4, 13, 4);
    accessState.setBackground(box(0xff415873, 20, 0));
    row.addView(accessState);
    gap(card, 9);
    TextView explanation = label("During a ride, Sangi reads Uber’s addresses and fare and taps the controls you approve. Selected ride details go to Gemini for voice replies.", 16, 0xffecf0f4);
    explanation.setLineSpacing(dp(4), 1);
    card.addView(explanation);
    gap(card, 13);
    rule(card, 0xff62758a);
    link(card, "Manage ride access in Android", PAPER, v -> access());
    LinearLayout voice = section(body, "Voice");
    settingRow(voice, "Reply language").setText("Automatic");
    copy(voice, "Sangi follows the language you speak.");
    gap(voice, 12);
    rule(voice, RULE);
    gap(voice, 12);
    micState = settingRow(voice, "Microphone");
    copy(voice, "The mic stays on during a conversation, even when Uber is open.");
    link(voice, "Manage microphone in Android", INK, v -> permissions());
    rule(voice, RULE);
    LinearLayout previous = section(body, "Previous booking");
    copy(previous, "Check an earlier request if you’re unsure whether it went through.");
    link(previous, "Review previous booking", INK, v -> reviewCheckpoint());
    LinearLayout calls = section(body, "Scam protection");
    copy(calls, "Check a caller’s request or share a message with Sangi to review its warning signs.");
    link(calls, "Call protection settings", INK, v -> startActivity(new Intent(this, CallCheckActivity.class)));
    LinearLayout pickup = section(body, "Pickup location");
    locationState = settingRow(pickup, "Phone location");
    preciseState = settingRow(pickup, "Precise location");
    link(pickup, "Phone location settings", INK, v -> startActivity(new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)));
    link(pickup, "Manage Sangi’s permissions", INK, v -> permissions());
    copy(pickup, "The same app assistance also lets Sangi check the YouTube title and playback controls when you ask.");
    updateSettings();
  }

  void copy(LinearLayout parent, String text) {
    gap(parent, 4);
    var copy = label(text, 16, MUTED);
    copy.setLineSpacing(dp(4), 1);
    parent.addView(copy);
  }

  LinearLayout section(LinearLayout parent, String name) {
    var section = column();
    pad(section, 5, 23, 5, 0);
    parent.addView(section);
    section.addView(heading(name, 30));
    gap(section, 9);
    return section;
  }

  TextView settingRow(LinearLayout parent, String name) {
    var row = new LinearLayout(this);
    row.setGravity(Gravity.CENTER_VERTICAL);
    parent.addView(row);
    row.addView(label(name, 18, INK), new LinearLayout.LayoutParams(0, -2, 1));
    var value = label("", 16, 0xff38645c);
    row.addView(value);
    return value;
  }

  void link(LinearLayout parent, String name, int color, View.OnClickListener click) {
    var row = new LinearLayout(this);
    row.setGravity(Gravity.CENTER_VERTICAL);
    row.setMinimumHeight(dp(48));
    row.setOnClickListener(click);
    var title = label(name, 16, color);
    title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
    row.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
    row.addView(label("›", 20, color));
    parent.addView(row);
  }

  void rule(LinearLayout parent, int color) {
    View line = new View(this);
    line.setBackgroundColor(color);
    parent.addView(line, -1, dp(1));
  }

  void permissions() {
    startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
        android.net.Uri.fromParts("package", getPackageName(), null)));
  }

  void updateSettings() {
    accessState.setText(RideAccess.current != null ? "On" : "Off");
    micState.setText(permissionState(Manifest.permission.RECORD_AUDIO));
    preciseState.setText(permissionState(Manifest.permission.ACCESS_FINE_LOCATION));
    var mgr = getSystemService(android.location.LocationManager.class);
    locationState.setText(mgr != null && mgr.isLocationEnabled() ? "On" : "Off");
  }

  String permissionState(String permission) {
    return checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED ? "Allowed" : "Off";
  }

  static boolean canClearCheckpoint(String reviewed, String current, boolean listening) {
    return !listening && reviewed.equals(current);
  }

  String currentOperation() throws Exception {
    var checkpoint = Backend.request("GET", "/v1/ride", null);
    return checkpoint.isNull("pending_operation") ? "" : checkpoint.getString("pending_operation");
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
                String operation = currentOperation();
                boolean pending = !operation.isEmpty() || getSharedPreferences("ride", 0).getBoolean("pending", false);
                runOnUiThread(
                    () -> {
                      if (isFinishing() || isDestroyed()) return;
                      if (!pending) {
                        Toast.makeText(this, "No saved booking attempt.", Toast.LENGTH_LONG).show();
                        return;
                      }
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
                                              if (!canClearCheckpoint(operation, currentOperation(), Voice.active != null)) {
                                                checkpointError();
                                                return;
                                              }
                                              if (!operation.isEmpty())
                                                Backend.request(
                                                    "POST",
                                                    "/v1/ride/reconcile",
                                                    RideFlow.json(
                                                        "checked_uber",
                                                        true,
                                                        "operation",
                                                        operation));
                                              boolean saved = getSharedPreferences("ride", 0)
                                                  .edit()
                                                  .remove("pending").remove("lastRideState")
                                                  .putString("message", "Ready for a new ride.")
                                                  .commit();
                                              if (saved) runOnUiThread(this::refresh);
                                              else checkpointError();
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
    if (inSettings) updateSettings();
    ui.post(repaint);
  }

  protected void onPause() {
    ui.removeCallbacks(repaint);
    super.onPause();
  }
}
