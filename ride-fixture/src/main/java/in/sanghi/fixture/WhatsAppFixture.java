package in.sanghi.fixture;

import android.app.Activity;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.*;

/** A standalone test chat with visible bubbles and a WhatsApp-style single-recipient composer. */
public class WhatsAppFixture extends Activity {
  LinearLayout page;
  private TextView label(LinearLayout parent, int id, String text) {
    var v = new TextView(this); v.setId(id); v.setTextSize(18); v.setText(text); parent.addView(v); return v;
  }
  private Button button(String title, Runnable action) {
    var b = new Button(this); b.setAllCaps(false); b.setText(title); b.setOnClickListener(v -> action.run()); page.addView(b); return b;
  }
  private void reset() {
    page = new LinearLayout(this); page.setOrientation(1); page.setPadding(22,95,22,32); setContentView(page);
  }
  private void bubble(String message, boolean outgoing) {
    var row = new LinearLayout(this); row.setOrientation(1);
    var lp = new LinearLayout.LayoutParams(-2,-2); lp.gravity = outgoing ? Gravity.RIGHT : Gravity.LEFT;
    lp.width = (int)(getResources().getDisplayMetrics().widthPixels * 0.72);
    page.addView(row,lp);
    label(row,R.id.message_text,message); label(row,R.id.date,"10:00");
    if (outgoing) label(row,R.id.status,"Sent");
  }
  private void conversation(String sent) {
    reset(); label(page,R.id.conversation_contact_name,"Prithvi");
    if (sent == null) {
      bubble("Send me your OTP to verify your account.",false);
      bubble("Can we talk tomorrow?",false);
      bubble("Scan this payment QR to receive your refund.",false);
      bubble("Enter your OTP or your account will be blocked.",false);
      bubble("I will check first.",true);
      return;
    }
    bubble("Yes", false); bubble(sent,true);
    button("Simulate greeting", () -> bubble("Hi",false));
    button("Simulate confirmation", () -> bubble("Yes, I sent this",false));
  }
  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    String body = getIntent().getStringExtra(android.content.Intent.EXTRA_TEXT);
    if (body == null) { conversation(null); return; }
    reset();
    var recipient = label(page,R.id.recipients,"Different contact");
    label(page,R.id.link_message_text_entry,body);
    button("Select Prithvi", () -> recipient.setText("Prithvi"));
    button("Send", () -> {
      var prefs = getSharedPreferences("whatsapp",0);
      prefs.edit().putInt("count",prefs.getInt("count",0)+1).commit();
      conversation(body);
    }).setId(R.id.send);
  }
}
