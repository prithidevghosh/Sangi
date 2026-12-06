package in.sanghi.ride;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.provider.ContactsContract.CommonDataKinds.Phone;
import android.telephony.PhoneNumberUtils;
import android.telephony.TelephonyManager;
import android.view.View;
import android.widget.*;
import java.util.Locale;

public final class TrustedContactActivity extends Activity {
  static final String QUESTION = "question";
  private SharedPreferences prefs;
  private LinearLayout page;
  private EditText draft;
  private TextView result;
  private String question;
  private final SharedPreferences.OnSharedPreferenceChangeListener changed = (p, key) -> {
    if ("state".equals(key) && result != null) result.setText(resultText());
  };

  static Intent intent(Context c, String question) {
    return new Intent(c, TrustedContactActivity.class).putExtra(QUESTION, question);
  }

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    prefs = TrustedWhatsApp.prefs(this);
    question = state == null ? getIntent().getStringExtra(QUESTION) : state.getString("question");
    if (question == null || question.isBlank()) question = "Did you send me this message?";
    render();
  }

  @Override public void onSaveInstanceState(Bundle state) {
    super.onSaveInstanceState(state);
    state.putString("question", draft == null ? question : draft.getText().toString());
  }

  @Override public void onResume() {
    super.onResume();
    if (!FamilySharing.require(this)) { finish(); return; }
    prefs.registerOnSharedPreferenceChangeListener(changed);
    if (draft != null) question = draft.getText().toString();
    render();
  }

  @Override public void onPause() {
    prefs.unregisterOnSharedPreferenceChangeListener(changed);
    super.onPause();
  }

  private TextView text(String content, int size) {
    var view = new TextView(this);
    view.setText(content);
    view.setTextColor(Home.INK);
    view.setTextSize(size);
    page.addView(view);
    return view;
  }

  private void button(String label, View.OnClickListener action) {
    var view = new Button(this);
    view.setAllCaps(false);
    view.setText(label);
    view.setOnClickListener(action);
    page.addView(view);
  }

  private String resultText() {
    String state = TrustedWhatsApp.state(this);
    String reply = prefs.getString("reply", "");
    return TrustedWhatsApp.description(state) + (reply.isEmpty() ? "" : "\nTheir reply: “" + reply + "”");
  }

  private void render() {
    var scroll = new ScrollView(this);
    scroll.setBackgroundColor(Home.PAPER);
    scroll.setFitsSystemWindows(true);
    page = new LinearLayout(this);
    page.setOrientation(LinearLayout.VERTICAL);
    int pad = Math.round(getResources().getDisplayMetrics().density * 24);
    page.setPadding(pad, pad, pad, pad);
    scroll.addView(page);
    setContentView(scroll);
    text("Check with a trusted contact", 27);
    String name = prefs.getString("name", "");
    text(name.isEmpty() ? "Choose a phone number you already trust from your contacts."
        : name + "\n" + prefs.getString("phone", ""), 18);
    String state = TrustedWhatsApp.state(this);
    draft = null;
    result = text(resultText(), 17);
    result.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    if (TrustedWhatsApp.unresolved(state)) {
      text("Keep this WhatsApp chat visible, or reopen it to check for a reply.", 16);
      button("Open the chat", v -> {
        try { startActivity(TrustedWhatsApp.chatIntent(prefs.getString("phone", ""), "")); }
        catch (ActivityNotFoundException e) { toast("WhatsApp is unavailable."); }
      });
      button("Stop checking", v -> new AlertDialog.Builder(this).setTitle("Stop waiting for this reply?")
          .setNegativeButton("Keep waiting", null).setPositiveButton("Stop checking", (d, w) -> {
            prefs.edit().remove("state").remove("body").remove("reply").commit();
            render();
          }).show());
    } else {
      button(name.isEmpty() ? "Choose contact" : "Change contact", v -> pickContact());
      button("Use a WhatsApp contact name", v -> {
        var field = new EditText(this);
        field.setSingleLine(true);
        field.setHint("Exact name in WhatsApp");
        new AlertDialog.Builder(this).setTitle("Which WhatsApp contact?").setView(field)
            .setNegativeButton("Cancel", null).setPositiveButton("Use contact", (dialog, which) -> {
              String chosen = field.getText().toString().trim();
              if (chosen.isEmpty()) return;
              prefs.edit().putString("name", chosen).putString("phone", "").remove("state")
                  .remove("reply").remove("body").commit();
              render();
            }).show();
      });
      if (!name.isEmpty()) {
        if (prefs.getString("phone", "").isEmpty()) text("Select " + name + " in WhatsApp when it opens.", 16);
        draft = new EditText(this);
        draft.setHint("Question for " + name);
        draft.setText(question);
        draft.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(300)});
        page.addView(draft);
        text("The question will be sent in WhatsApp and signed by Sangi. Leave out private codes.", 16);
        button("Send to " + name + " on WhatsApp", v -> {
          String content = draft.getText().toString().trim();
          if (content.isEmpty()) { draft.setError("Enter your question."); return; }
          if (RideAccess.current == null) {
            new AlertDialog.Builder(this).setMessage("Enable Sangi assistance so it can verify this WhatsApp chat, send your question once, and look for the reply.")
                .setPositiveButton("Open settings", (d,w) -> startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)))
                .setNegativeButton("Cancel", null).show();
            return;
          }
          if (!TrustedWhatsApp.begin(this, content)) toast("Couldn’t start this WhatsApp check.");
          render();
        });
      }
    }
    button("Done", v -> finish());
  }

  private void pickContact() {
    if (draft != null) question = draft.getText().toString();
    try {
      startActivityForResult(new Intent(Intent.ACTION_PICK, Phone.CONTENT_URI), 1);
    } catch (ActivityNotFoundException e) { toast("No contacts picker is available."); }
  }

  @Override protected void onActivityResult(int request, int code, Intent data) {
    super.onActivityResult(request, code, data);
    if (request != 1 || code != RESULT_OK || data == null || data.getData() == null) return;
    try (var row = getContentResolver().query(data.getData(), new String[]{Phone.DISPLAY_NAME,
        Phone.NUMBER, Phone.NORMALIZED_NUMBER}, null, null, null)) {
      if (row == null || !row.moveToFirst()) { toast("Couldn’t read the selected contact."); return; }
      String name = row.getString(0), phone = row.getString(2);
      if (phone == null || !phone.matches("\\+[1-9][0-9]{6,14}")) {
        var tel = getSystemService(TelephonyManager.class);
        String region = tel == null ? "" : tel.getNetworkCountryIso();
        if (region == null || region.isEmpty()) region = Locale.getDefault().getCountry();
        phone = PhoneNumberUtils.formatNumberToE164(row.getString(1), region.toUpperCase(Locale.ROOT));
      }
      if (name == null || name.isBlank() || phone == null || !phone.matches("\\+[1-9][0-9]{6,14}")) {
        toast("Choose a contact with a phone number including its country code."); return;
      }
      prefs.edit().putString("name",name).putString("phone",phone).remove("body").remove("reply").remove("state").commit();
      render();
    } catch (RuntimeException e) { toast("Couldn’t read the selected contact."); }
  }

  private void toast(String message) { Toast.makeText(this, message, Toast.LENGTH_LONG).show(); }
}
