package in.sanghi.ride;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.view.WindowManager;
import android.widget.*;
import org.json.*;

/** Only the selection service can launch this screen. Nothing from a chat is saved in instance state. */
public final class WhatsAppAssessment extends Activity {
  private String selected;
  private LinearLayout page;
  private TextToSpeech speech;
  private android.media.MediaPlayer warning;
  private boolean ready;
  private boolean active;
  private String pendingSpeech;

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    if (!FamilySharing.require(this)) { finish(); return; }
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    selected = getIntent().getStringExtra("selected");
    boolean voiceCheck = getIntent().getBooleanExtra("voice_check", false);
    setIntent(new Intent());
    if (selected == null || selected.isBlank() || selected.length() > 12000) { finish(); return; }
    speech = new TextToSpeech(this, code -> {
      if (isDestroyed() || code != TextToSpeech.SUCCESS || speech == null || speech.getVoices() == null) return;
      for (var voice : speech.getVoices()) {
        if ("en".equals(voice.getLocale().getLanguage()) && !voice.isNetworkConnectionRequired()
            && (voice.getFeatures() == null || !voice.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED))) {
          ready = speech.setVoice(voice) == TextToSpeech.SUCCESS;
          break;
        }
      }
      if (pendingSpeech != null) speak(pendingSpeech);
    });
    screen();
    label("Check this WhatsApp message", 26);
    String preview = redact(selected);
    label("“" + preview.substring(0, Math.min(160, preview.length())) + (preview.length() > 160 ? "…”" : "”"), 20);
    label("Check with Gemini sends this selected text with numbers and links masked. You can also check on this phone.", 18);
    button("Check with Gemini", () -> assess(true));
    button("Check on this phone", () -> assess(false));
    if (voiceCheck) button("Ask by voice again", this::listen);
    button("Cancel", this::finish);
    if (voiceCheck) listen();
  }

  private void listen() {
    var intent = new Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
    if (TrustedWhatsApp.PACKAGE.equals("in.sanghi.fixture")) intent.setPackage(TrustedWhatsApp.PACKAGE);
    intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL,
        android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
    intent.putExtra(android.speech.RecognizerIntent.EXTRA_PROMPT, "Ask Sangi: Is this message real or a scam?");
    try { startActivityForResult(intent, 41); }
    catch (android.content.ActivityNotFoundException error) {
      label("Voice input is unavailable. Tap Check with Gemini to continue.", 18);
    }
  }

  static boolean wantsCheck(String words) {
    String command = words.toLowerCase(java.util.Locale.ROOT);
    if (command.matches(".*(cancel|never mind|don't check|do not check|मत जाँच|मत जांच).*")) return false;
    return command.matches(".*(\\b(check|scam|fraud|real|fake|genuine|safe|trust(ed|worthy)?)\\b|फ्रॉड|फ्राड|स्कैम|असली|नकली|धोखा|सही है|जाँच|जांच|चेक|আসল|নকল|প্রতারণা|যাচাই).*");
  }

  @Override protected void onActivityResult(int request, int code, Intent data) {
    super.onActivityResult(request, code, data);
    if (request != 41 || code != RESULT_OK || data == null) return;
    var words = data.getStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS);
    if (words != null && !words.isEmpty() && wantsCheck(words.get(0))) assess(true);
    else label("To check this message, ask “Is this a scam?” or tap Check with Gemini.", 18);
  }

  static String redact(String input) {
    return input.replaceAll("(?i)(?:https?://|www\\.)\\S+", "[link]")
        .replaceAll("[\\w.+-]+@[\\w.-]+", "[address]")
        .replaceAll("\\p{Nd}(?:[ ()+.-]*\\p{Nd})*", "[number]");
  }

  private void assess(boolean online) {
    var signals = MessageSignals.inspect(selected);
    JSONObject local = null;
    try (var stream = getAssets().open("message_policy.json");
         var scanner = new java.util.Scanner(stream, "UTF-8").useDelimiter("\\A")) {
      JSONArray rules = new JSONArray(scanner.next());
      for (int i=0; i<rules.length(); i++) {
        var row = rules.getJSONObject(i);
        if (signals.contains(row.getString("signal"))) { local = row; break; }
      }
    } catch (Exception ignored) {}
    if (local == null) local = RideFlow.json("title","Check unavailable","next","Verify independently using a number you know.");
    final JSONObject offline = local;
    if (!online) { result(offline, "Checked on this phone."); return; }
    screen(); label("Checking the selected message…", 24);
    button("Cancel", this::finish);
    final JSONObject payload = RideFlow.json("text", redact(selected), "signals", new JSONArray(signals));
    new Thread(() -> {
      JSONObject reviewed = offline;
      String source = "Gemini unavailable. Showing the on-device check.";
      try {
        JSONObject remote = Backend.request("POST", "/v1/safety/whatsapp-review", payload);
        if (remote.has("title") && remote.has("reason") && remote.has("next")) {
          reviewed = remote;
          source = "gemini".equals(remote.optString("source")) ? "Reviewed with Gemini." : "Based on on-device warning signs.";
        }
      } catch (Exception ignored) {}
      final JSONObject verified = reviewed;
      final String credit = source;
      runOnUiThread(() -> { if (!isDestroyed() && !isFinishing()) result(verified, credit); });
    }, "sangi-whatsapp-review").start();
  }

  private void result(JSONObject row, String source) {
    boolean fraud = "high_risk".equals(row.optString("level"));
    FamilyEvent.record(this, "message", fraud ? "whatsapp_fraud" : "whatsapp_review",
        true, fraud ? row.optString("signal") : null);
    screen();
    label(row.optString("title"), 28);
    label(row.optString("reason"), 20);
    String evidence = row.optString("evidence");
    if (!evidence.isBlank() && redact(selected).contains(evidence)) label("In the message: “" + evidence + "”", 18);
    label(row.optString("next"), 20);
    label(source + " Sender identity is unverified.", 16);
    String advice = row.optString("title") + ". " + row.optString("reason") + " " + row.optString("next");
    String spoken = fraud ? "This looks like fraud. Stop here. Do not reply or follow their instructions. " + row.optString("reason") : advice;
    button("Hear this advice", () -> speak(spoken));
    if (row.optBoolean("ask_contact", !"high_risk".equals(row.optString("level")))) {
      String name = TrustedWhatsApp.prefs(this).getString("name", "");
      String question = switch (row.optString("signal")) {
        case "urgent_payment", "impersonation" -> "Did you send me a WhatsApp request asking me to do something for you?";
        case "link" -> "Did you send me a link on WhatsApp?";
        default -> "Did you send me the WhatsApp message I just received?";
      };
      button(name.isEmpty() ? "Ask someone I trust" : "Ask " + name, () ->
          startActivity(TrustedContactActivity.intent(this, question)));
    }
    button("Done", this::finish);
    speak(spoken);
  }

  private void speak(String words) {
    pendingSpeech = words;
    var audio = getSystemService(android.media.AudioManager.class);
    if (!active || audio.getMode() != android.media.AudioManager.MODE_NORMAL) return;
    if (!ready && words.startsWith("This looks like fraud.")) {
      if (warning == null) warning = android.media.MediaPlayer.create(this, R.raw.whatsapp_fraud_warning);
      if (warning != null) {
        warning.seekTo(0);
        warning.start();
        pendingSpeech = null;
      }
    } else if (ready) {
      speech.speak(words, TextToSpeech.QUEUE_FLUSH, null, "whatsapp-check");
      pendingSpeech = null;
    }
  }

  private void screen() {
    var scroll = new ScrollView(this);
    scroll.setBackgroundColor(Home.PAPER);
    page = new LinearLayout(this);
    page.setOrientation(LinearLayout.VERTICAL);
    int p = Math.round(getResources().getDisplayMetrics().density * 22);
    page.setPadding(p,p*2,p,p);
    scroll.addView(page); setContentView(scroll);
  }
  private void label(String s, int size) {
    var view = new TextView(this); view.setText(s); view.setTextSize(size);
    view.setTextColor(Home.INK); page.addView(view);
  }
  private void button(String s, Runnable r) {
    var b = new Button(this); b.setText(s); b.setAllCaps(false);
    b.setOnClickListener(v -> r.run()); page.addView(b);
  }
  @Override protected void onResume() { super.onResume(); active = true; if (pendingSpeech != null) speak(pendingSpeech); }
  @Override protected void onPause() { active=false; pendingSpeech=null; if (warning != null) { warning.release(); warning = null; } if (speech!=null) speech.stop(); super.onPause(); }
  @Override protected void onDestroy() { if(speech!=null) speech.shutdown(); super.onDestroy(); }
}
