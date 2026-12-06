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

  static final int INK = 0xff1e3251, PAPER = 0xfffff9ef, MUTED = 0xff4c5661, RULE = 0xffccad8a, APRICOT = 0xfffde2c2;
  private TextView status, button;
  private VoiceWaveView wave;
  private ImageView dialIcon;
  private boolean dialActive;
  Typeface serif;
  private CompanionSettings preferences;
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
    if (OPEN_SETTINGS.equals(getIntent().getAction())) {
      preferences = new CompanionSettings(this);
      setContentView(preferences.screen());
      return;
    }
    setContentView(R.layout.companion_home);
    TextView word = findViewById(R.id.wordmark);
    word.setTypeface(serif);
    TextView setup = findViewById(R.id.home_settings);
    setup.setBackground(box(APRICOT, 24, RULE));
    setup.setOnClickListener(v -> startActivity(new Intent(this, Home.class).setAction(OPEN_SETTINGS)));
    FrameLayout artwork = findViewById(R.id.artwork);
    var config = getResources().getConfiguration();
    int artSize = dp(Math.min(340, Math.min(config.screenWidthDp - 48, config.screenHeightDp * .36f)));
    artwork.setLayoutParams(new FrameLayout.LayoutParams(artSize, artSize, Gravity.CENTER));
    findViewById(R.id.voice_panel).setBackground(sheet(36));
    wave = findViewById(R.id.voice_wave);
    dialIcon = findViewById(R.id.dial_symbol);
    status = findViewById(R.id.home_status);
    button = findViewById(R.id.talk);
    button.setTypeface(serif);
    button.setOnClickListener(v -> {
      if (Voice.active == null) begin();
      else {
        if (Voice.active.live != null) Voice.active.live.endReason = "user_stop";
        stopService(new Intent(this, Voice.class));
      }
    });
    findViewById(R.id.voice_dial).setOnClickListener(v -> button.performClick());
    findViewById(R.id.home_call_check).setOnClickListener(v -> startActivity(new Intent(this, CallCheckActivity.class)));
    if (OPEN_ACCESS.equals(getIntent().getAction())) access();
  }

  GradientDrawable sheet(int radius) {
    GradientDrawable background = box(PAPER, 0, 0);
    int r = dp(radius);
    background.setCornerRadii(new float[] {r,r,r,r,0,0,0,0});
    return background;
  }

  void refresh() {
    if (preferences != null) {
      preferences.refresh();
      return;
    }
    boolean talking = Voice.active != null;
    var prefs = getSharedPreferences("ride", 0);
    String hint = prefs.getString(prefs.getBoolean("pending", false) ? "message" : "voiceNotice", "");
    if (talking) {
      hint = Voice.active.caption;
      if (hint.startsWith("Listening")) hint = "Listening. Go ahead.";
    } else if (hint.isEmpty()) hint = "Tap the mic and speak in your language.";
    if (!hint.contentEquals(status.getText())) status.setText(hint);
    String action = talking ? "End conversation" : needsInvite() ? "Activate this phone" : "Talk to Sangi";
    if (!action.contentEquals(button.getText())) button.setText(action);
    wave.setVisibility(talking && android.animation.ValueAnimator.areAnimatorsEnabled() ? View.VISIBLE : View.INVISIBLE);
    if (dialActive != talking) {
      dialActive = talking;
      dialIcon.setImageResource(talking ? R.drawable.dial_stop : R.drawable.dial_microphone);
    }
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
