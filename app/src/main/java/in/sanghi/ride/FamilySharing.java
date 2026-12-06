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
    request("GET", "/device", null, this::remember);
  }

  private void remember(JSONObject link) {
    getSharedPreferences("family", 0).edit().putString("member", link.optString("member"))
        .putString("name", link.optString("name")).apply();
    show();
  }

  private void show() {
    page.removeAllViews();
    button("Back to Settings", this::finish);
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
      button("Stop sharing", () -> request("DELETE", "/device", null, ignored -> remember(new JSONObject())));
      return;
    }
    status.setText("Scan the code on your family member’s dashboard or enter their pairing code.");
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
    if (scan != null && scan.getContents() != null) check(scan.getContents());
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
            + ". They will see when you use Sangi for voice, rides, YouTube and safety checks. You can stop sharing here.")
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Start sharing", (dialog, which) -> request("POST", "/device", body, this::remember))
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
          if (!isDestroyed()) status.setText("Couldn’t confirm the family connection. Check the network and pairing code, then try again.");
        });
      }
    });
  }
}
