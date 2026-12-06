package in.sanghi.ride;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.app.role.RoleManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.text.DateFormat;
import java.util.Date;

/** A touch-only call companion. All choices and the optional trusted number stay on this phone. */
public final class CallCheckActivity extends Activity {
  private static final int INK = 0xff182e2e, PAPER = 0xfffcf8f1, GREEN = 0xff205956;
  private LinearLayout page;

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    if (state == null) FamilyEvent.record(this, "call", "call_check");
    setTitle("Check this call");
  }

  @Override public void onResume() {
    super.onResume();
    if (!FamilySharing.require(this)) { finish(); return; }
    render();
  }

  private int dp(int size) { return Math.round(size * getResources().getDisplayMetrics().density); }

  private TextView text(String words, int size, boolean heading) {
    TextView view = new TextView(this);
    view.setText(words);
    view.setTextSize(size);
    view.setTextColor(INK);
    if (heading) view.setTypeface(Typeface.SERIF);
    view.setPadding(0, dp(heading ? 18 : 5), 0, dp(5));
    page.addView(view);
    return view;
  }

  private void button(String label, boolean important, Runnable action) {
    Button b = new Button(this);
    b.setText(label);
    b.setAllCaps(false);
    b.setMinHeight(dp(52));
    b.setTextSize(17);
    b.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
    b.setTextColor(important ? Color.WHITE : INK);
    b.setPadding(dp(16), dp(8), dp(16), dp(8));
    GradientDrawable bg = new GradientDrawable();
    bg.setCornerRadius(dp(16));
    bg.setColor(important ? GREEN : 0xffedf1eb);
    b.setBackgroundTintList(null);
    b.setBackground(new android.graphics.drawable.RippleDrawable(
        ColorStateList.valueOf(0x33489788), bg, null));
    LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
    lp.topMargin = dp(7);
    page.addView(b, lp);
    b.setOnClickListener(v -> action.run());
  }

  private void choice(String label, String category) {
    button(label, false, () -> { CallProtection.report(this, category); FamilyEvent.record(this, "call", "call_report"); render(); });
  }

  private void render() {
    ScrollView scroll = new ScrollView(this);
    page = new LinearLayout(this);
    page.setOrientation(LinearLayout.VERTICAL);
    page.setPadding(dp(22), dp(14), dp(22), dp(34));
    scroll.setBackgroundColor(PAPER);
    scroll.addView(page);
    setContentView(scroll);
    text("Check this call", 36, true);
    var result = CallProtection.latest(this);
    String level = result.optString("level");
    long screened = result.optLong("screenedAt");
    if (screened > 0) {
      text("Last screened call · " + DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
          .format(new Date(screened)), 15, false);
    }
    if (result.optString("state").equals("call_assessed")) {
      String heading = level.equals("high") ? "High scam risk" : level.equals("caution") ? "Use caution" : "No specific warning";
      text(heading, 27, true);
      text(result.optString("reason") + " " + result.optString("guidance"), 18, false)
          .setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE);
    }
    if (result.optBoolean("paymentHold"))
      text("Sangi pauses ride requests during a call.", 16, false);
    if (result.optBoolean("warningOpen")) {
      button("I’ve ended the call and checked independently", true, () -> {
        if (!CallProtection.clearAfterCall(this)) { notice("End the call before clearing this warning."); return; }
        getSystemService(NotificationManager.class).cancel(SangiCallScreeningService.NOTICE);
        render();
      });
    }
    text("What did they ask you to do?", 23, true);
    text("Choose what you heard. Keep the code or account details to yourself.", 17, false);
    choice("Share a login code, bank OTP or PIN", "share_code");
    choice("Share my screen or install remote access", "remote_access");
    choice("Pay to avoid arrest or disconnection", "threatened_payment");
    choice("Make a payment", "payment");
    choice("I already sent money to a suspected scammer", "money_lost");
    choice("A code arrived but nobody asked for it", "otp_notice");
    choice("I’m unsure", "unsure");
    text("Check independently", 23, true);
    String trusted = getSharedPreferences("sangi_trusted_callback", MODE_PRIVATE).getString("number", "");
    if (!trusted.isEmpty()) button("Open trusted number in dialer", false, () -> {
      if (CallProtection.inCall(this)) { notice("End the current call first."); return; }
      Intent dial = new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", trusted, null));
      try { startActivity(dial); } catch (android.content.ActivityNotFoundException e) { notice("No dialer is available."); }
    });
    button(trusted.isEmpty() ? "Set a trusted callback number" : "Change trusted number", false, this::editTrusted);
    text("Incoming-call alerts", 23, true);
    boolean held = CallProtection.roleHeld(this);
    if (Build.VERSION.SDK_INT >= 29 && getSystemService(RoleManager.class).isRoleAvailable(RoleManager.ROLE_CALL_SCREENING)) {
      text(held ? "Sangi is your caller-ID app. Call checks run on this phone." :
          "Choose Sangi as your caller-ID app for carrier checks on eligible incoming calls. This changes which app screens calls.", 16, false);
      if (!held) button("Choose caller-ID app", false, () -> {
        RoleManager roles = getSystemService(RoleManager.class);
        startActivity(roles.createRequestRoleIntent(RoleManager.ROLE_CALL_SCREENING));
      });
      if (!getSystemService(NotificationManager.class).areNotificationsEnabled()) {
        button("Allow call alerts", false, () -> {
          if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
              && (!getPreferences(0).getBoolean("asked", false) || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS))) {
            getPreferences(0).edit().putBoolean("asked", true).apply();
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 31);
          } else startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
        });
      }
    } else text("Automatic caller-ID screening is unavailable on this phone. You can use this checklist during a call.", 16, false);
    button("Done", false, this::finish);
  }

  private void editTrusted() {
    if (CallProtection.inCall(this)) { notice("End the call before setting a trusted number."); return; }
    EditText field = new EditText(this);
    field.setInputType(InputType.TYPE_CLASS_PHONE);
    var prefs = getSharedPreferences("sangi_trusted_callback", MODE_PRIVATE);
    field.setText(prefs.getString("number", ""));
    AlertDialog d = new AlertDialog.Builder(this).setTitle("Trusted callback number")
        .setMessage("Use a number you checked separately, such as the number printed on your bank card. Leave it empty to remove it.")
        .setView(field).setNegativeButton("Cancel", null).setPositiveButton("Save", null).create();
    d.setOnShowListener(dialog -> d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
      if (CallProtection.inCall(this)) { d.dismiss(); notice("End the call before changing a trusted number."); return; }
      String n = field.getText().toString().replaceAll("[()\\s-]", "");
      if (!n.isEmpty() && !n.matches("\\+?[0-9]{5,15}")) { field.setError("Enter a telephone number with 5–15 digits."); return; }
      prefs.edit().putString("number", n).apply();
      d.dismiss(); render();
    }));
    d.show();
  }

  private void notice(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }
}
