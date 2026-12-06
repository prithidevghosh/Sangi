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
    ScrollView scroll = new ScrollView(this);
    scroll.setFillViewport(true);
    scroll.setFitsSystemWindows(true);
    scroll.setBackgroundColor(PAPER);
    LinearLayout page = column();
    page.setPadding(dp(24), dp(20), dp(24), dp(22));
    scroll.addView(page);
    setContentView(scroll);
    LinearLayout bar = new LinearLayout(this);
    bar.setGravity(Gravity.CENTER_VERTICAL);
    page.addView(bar);
    TextView word = label("Sangi", 38, INK);
    word.setTypeface(serif);
    bar.addView(word, new LinearLayout.LayoutParams(0, -2, 1));
    setup = label("Settings", 16, INK);
    setup.setGravity(Gravity.CENTER);
    setup.setPadding(dp(16), 0, dp(16), 0);
    setup.setBackground(box(PAPER, 28, RULE));
    setup.setOnClickListener(v -> settings());
    bar.addView(setup, -2, dp(48));
    ImageView artwork = new ImageView(this);
    artwork.setImageResource(R.drawable.sangi_radio);
    artwork.setScaleType(ImageView.ScaleType.FIT_CENTER);
    page.addView(artwork, new LinearLayout.LayoutParams(-1, dp(250), 1));
    details = label("", 16, MUTED);
    page.addView(details);
    page.addView(new Space(this), new LinearLayout.LayoutParams(1, dp(22), 1));
    status = label("", 16, MUTED);
    status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    page.addView(status);
    gap(page, 10);
    button = label("Talk to Sangi", 22, PAPER);
    button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
    button.setGravity(Gravity.CENTER);
    button.setBackground(box(INK, 34, 0));
    button.setOnClickListener(
        v -> {
          if (Voice.active != null) {
            Voice.active.live.endReason = "user_stop";
            stopService(new Intent(this, Voice.class));
          }
          else begin();
        });
    FrameLayout dial = new FrameLayout(this);
    dial.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
    wave = new VoiceWaveView(this);
    dial.addView(wave, new FrameLayout.LayoutParams(dp(160), dp(160), Gravity.CENTER));
    ImageView dialFace = new ImageView(this);
    dialFace.setImageResource(R.drawable.voice_dial);
    dial.addView(dialFace, new FrameLayout.LayoutParams(dp(118), dp(118), Gravity.CENTER));
    dialIcon = new ImageView(this);
    dialIcon.setColorFilter(INK);
    dial.addView(dialIcon, new FrameLayout.LayoutParams(dp(32), dp(32), Gravity.CENTER));
    dial.setOnClickListener(v -> button.performClick());
    page.addView(dial, -1, dp(160));
    page.addView(button, -1, dp(56));
    Button callCheck = new Button(this);
    callCheck.setText("Check this call");
    callCheck.setAllCaps(false);
    callCheck.setOnClickListener(v -> startActivity(new Intent(this, CallCheckActivity.class)));
    page.addView(callCheck);
    if (OPEN_SETTINGS.equals(getIntent().getAction())) settings();
    else if (OPEN_ACCESS.equals(getIntent().getAction())) access();
  }

  void refresh() {
    var prefs = getSharedPreferences("ride", 0);
    String msg = prefs.getString(Voice.active != null || prefs.getBoolean("pending", false)
        ? "message" : "voiceNotice", "");
    if (!msg.contentEquals(details.getText())) details.setText(msg);
    String state = Voice.active != null ? Voice.active.caption : "Ready when you are";
    if (!state.contentEquals(status.getText())) status.setText(state);
    String action = Voice.active != null ? "End voice session" : needsInvite() ? "Activate this phone" : "Talk to Sangi";
    if (!action.contentEquals(button.getText())) button.setText(action);
    boolean talking = Voice.active != null;
    wave.setVisibility(talking && android.animation.ValueAnimator.areAnimatorsEnabled() ? View.VISIBLE : View.INVISIBLE);
    dialIcon.setImageResource(talking ? android.R.drawable.ic_media_pause : android.R.drawable.ic_btn_speak_now);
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
    if (openedForControls()) notice.setOnDismissListener(d -> finish());
  }

  void settings() {
    LinearLayout l = column();
    l.setPadding(dp(22), dp(12), dp(22), 0);
    l.addView(
        label(
            "Sangi connects to its voice server when you tap Talk. The microphone stays active"
                + " while you use Uber.",
            16,
            MUTED));
    gap(l, 12);
    var locationManager = getSystemService(android.location.LocationManager.class);
    String permissionStatus = "App assistance: " + (RideAccess.current != null ? "On" : "Off")
        + "\nPhone location: " + (locationManager != null && locationManager.isLocationEnabled() ? "On" : "Off")
        + "\nPrecise location: " + permissionState(Manifest.permission.ACCESS_FINE_LOCATION)
        + "\nMicrophone: " + permissionState(Manifest.permission.RECORD_AUDIO)
        + "\nReply language: Automatic";
    l.addView(label(permissionStatus, 16, MUTED));
    Button perm = new Button(this);
    perm.setAllCaps(false);
    perm.setText("Ride accessibility settings");
    l.addView(perm);
    Button location = new Button(this);
    location.setText("Phone location settings");
    location.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)));
    l.addView(location);
    Button permissions = new Button(this);
    permissions.setText("Microphone and location permissions");
    permissions.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
        android.net.Uri.fromParts("package", getPackageName(), null))));
    l.addView(permissions);
    Button calls = new Button(this);
    calls.setText("Call protection settings");
    calls.setOnClickListener(v -> startActivity(new Intent(this, CallCheckActivity.class)));
    l.addView(calls);
    var clear = new Button(this);
    clear.setAllCaps(false);
    clear.setText("Review previous booking");
    l.addView(clear);
    clear.setOnClickListener(v -> reviewCheckpoint());
    var settingsScroll = new ScrollView(this);
    settingsScroll.addView(l);
    var shown =
        new AlertDialog.Builder(this)
            .setTitle("Sangi settings")
            .setView(settingsScroll)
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
    ui.post(repaint);
  }

  protected void onPause() {
    ui.removeCallbacks(repaint);
    super.onPause();
  }
}
