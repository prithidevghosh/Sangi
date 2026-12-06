package in.sanghi.ride;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;
import android.widget.*;
import com.google.zxing.integration.android.IntentIntegrator;
import java.util.Locale;
import java.util.function.Consumer;
import org.json.JSONObject;

public final class FamilySharing extends Activity {
  static boolean linked(android.content.Context context) {
    return !context.getSharedPreferences("family", MODE_PRIVATE).getString("member", "").isEmpty();
  }

  static boolean require(Activity activity) {
    if (linked(activity)) return true;
    activity.startActivity(new Intent(activity, FamilySharing.class));
    return false;
  }

  private LinearLayout page;
  private TextView status;
  private EditText code;
  private boolean busy;

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    page = new LinearLayout(this);
    page.setOrientation(LinearLayout.VERTICAL);
    int inset = (int)(24 * getResources().getDisplayMetrics().density);
    page.setPadding(inset, inset * 2, inset, inset);
    page.setBackgroundColor(Home.PAPER);
    ScrollView scroll = new ScrollView(this);
    scroll.addView(page);
    setContentView(scroll);
    show();
    request("GET", "/device", null, link -> {
      if (!getSharedPreferences("family", 0).getString("member", "").equals(link.optString("member"))) remember(link);
    });
  }

  private void remember(JSONObject link) {
    getSharedPreferences("family", 0).edit().putString("member", link.optString("member"))
        .putString("name", link.optString("name")).apply();
    show();
  }

  private void show() {
    page.removeAllViews();
    button("Back", this::finish);
    TextView heading = new TextView(this);
    heading.setText("Family sharing");
    heading.setTextSize(34);
    heading.setTypeface(android.graphics.Typeface.SERIF);
    heading.setTextColor(Home.INK);
    page.addView(heading);
    status = new TextView(this);
    status.setTextSize(18);
    status.setTextColor(Home.INK);
    page.addView(status);
    var prefs = getSharedPreferences("family", 0);
    if (!prefs.getString("member", "").isEmpty()) {
      status.setText("Sharing Sangi activity with " + prefs.getString("name", "your family") + ".");
      button("Stop sharing", () -> new AlertDialog.Builder(this).setTitle("Leave this family?")
          .setMessage("New activity will stop appearing in this family’s journal. Join a family again to use Sangi.")
          .setNegativeButton("Stay connected", null)
          .setPositiveButton("Leave family", (d, which) -> request("DELETE", "/device", null, ignored -> {
            TrustedWhatsApp.prefs(this).edit().remove("state").remove("body").remove("reply").apply();
            remember(new JSONObject());
            stopService(new Intent(this, Voice.class));
          })).show());
      return;
    }
    status.setText("Join a family to use Sangi. Ask a family member to open their dashboard and add you. Then scan their QR code or type the invitation below.");
    code = new EditText(this);
    code.setSingleLine(true);
    code.setHint("Pairing code");
    page.addView(code);
    button("Enter code", () -> check(code.getText().toString()));
    button("Scan QR code", () -> new IntentIntegrator(this).setDesiredBarcodeFormats(IntentIntegrator.QR_CODE)
        .setPrompt("Scan the Sangi family code").setBeepEnabled(false).initiateScan());
  }

  private void button(String label, Runnable action) {
    Button b = new Button(this);
    b.setText(label);
    b.setAllCaps(false);
    b.setOnClickListener(v -> { if (!busy) action.run(); });
    page.addView(b);
  }

  @Override protected void onActivityResult(int request, int result, Intent intent) {
    super.onActivityResult(request, result, intent);
    var scan = IntentIntegrator.parseActivityResult(request, result, intent);
    if (scan != null && scan.getContents() != null) { code.setText(scan.getContents()); check(scan.getContents()); }
  }

  static String normalize(String text) {
    return text.replace("-", "").replace(" ", "").toUpperCase(Locale.ROOT);
  }

  private void check(String text) {
    String value = normalize(text);
    if (!value.matches("[A-Z2-9]{12}")) {
      status.setText("Enter the 12-character code shown on the Sangi dashboard.");
      return;
    }
    JSONObject body = RideFlow.json("code", value);
    request("POST", "/invitation", body, invite -> new AlertDialog.Builder(this)
        .setTitle("Share activity with " + invite.optString("family") + "?")
        .setMessage("You will appear as " + invite.optString("member")
            + ". They will see when you use Sangi for voice, rides, YouTube and safety checks. They see the app, action and time. Your words, addresses, message text and codes stay out of the family journal. You can leave here at any time.")
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Start sharing", (dialog, which) -> request("POST", "/device", body, joined -> { remember(joined); FamilyEvent.record(this, "sangi", "joined"); finish(); }))
        .show());
  }

  private void request(String method, String path, JSONObject body, Consumer<JSONObject> success) {
    if (busy) return;
    busy = true;
    Backend.http.dispatcher().executorService().execute(() -> {
      try {
        var response = Backend.request(method, "/v1/family" + path, body);
        runOnUiThread(() -> {
          busy = false;
          if (!isFinishing() && !isDestroyed()) success.accept(response);
        });
      } catch (Exception e) {
        android.util.Log.w("FamilySharing", method + " " + path + " failed: " + e.getClass().getSimpleName());
        runOnUiThread(() -> {
          busy = false;
          if (isDestroyed() || isFinishing()) return;
          if (e instanceof Backend.ResponseError error && error.status == 409 && method.equals("POST")) {
            request("GET", "/device", null, this::remember);
          } else if (e instanceof Backend.ResponseError error && error.status == 404 && path.equals("/invitation")) {
            status.setText("This invite is invalid or already used. Ask your family for a new code.");
          } else status.setText("Couldn’t reach the family dashboard. Check your connection and try again.");
        });
      }
    });
  }
}
