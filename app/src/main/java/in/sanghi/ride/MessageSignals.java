package in.sanghi.ride;

import java.text.Normalizer;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/** Only these fixed observations may leave the text-matching step. Never fetch or display a URL. */
final class MessageSignals {
  private static final int MAX_INPUT = 12000;
  private static final Pattern LINK = pattern("(?:https?\\s*:\\/\\/|www\\.|(?:bit\\.ly|tinyurl\\.com|t\\.co)\\/)");
  private static final Pattern CODE = pattern("\\botp\\b|one[- ]time (?:password|code)|verification code|login code|password|upi[- ]?pin|\\bcvv\\b|ओ[ .]?टी[ .]?पी|पासवर्ड|ओटीपी|ওটিপি|পাসওয়ার্ড|ఓటీపీ|ஓடிபி|ಒಟಿಪಿ|ઓટીપી|ਓਟੀਪੀ|ഒടിപി");
  private static final Pattern DISCLOSE = pattern("\\b(?:share|send|forward|tell|provide|disclose|give|read (?:out|back)|reply with)\\b|(?:भेज|बताइ|बताए|बताओ|बता दीज|साझा कर|शेयर कर|पाठवा|सांगा|ভাগ কর|পাঠা|জানান|বলুন|அனுப்பு|பகிர|పంప|చెప్ప|ಕಳುಹಿಸ|ಹಂಚಿ|મોકલો|જણાવો|ਭੇਜੋ|ਦੱਸੋ|അയയ്ക്ക)|(?:bhej|batao|bataiye|share karo)");
  // Look at the words qualifying the matched action. "Don't worry" can precede a real request.
  private static final Pattern NEGATED_BEFORE = pattern("(?:\\b(?:never|don't|don’t|do not|must not|cannot|shouldn't|shouldn’t|avoid|not|no need to)\\s*(?:(?:ever|directly|publicly|be|been|to)\\s+|(?:ask|asks) (?:you |anyone )?to\\s+|,?\\s*under any circumstances,?\\s*)*|beware of (?:requests? to )?|मत\\s*|मत करो\\s*|না\\s*|mat\\s*)$");
  private static final Pattern NEGATED_AFTER = pattern("^.{0,10}?(?:मत (?:करें|करना|दें)|न (?:करें|करना|दें)|नहीं|नका|नको|करू नये|বেন না|বেননা|না দেও|பகிராத|அனுப்பாத|వద్దు|ಬೇಡ|ಬೇಡಿ|ન કરશો|ਨਾ ਕਰੋ|അരുത്|mat (?:kar|bhej|de)|nahi)");
  private static final Pattern REMOTE = pattern("anydesk|teamviewer|quicksupport|remote (?:access|control)|screen[- ]?shar|share (?:your|the) screen|स्क्रीन (?:शेयर|साझा)|স্ক্রিন শেয়ার");
  private static final Pattern INSTALL = pattern("\\b(?:install|download|enable|start|allow|give|grant|share|turn on)\\b|इंस्टॉल|डाउनलोड|चालू कर|शेयर कर|ইনস্টল|ডাউনলোড|শেয়ার কর");
  private static final Pattern UPI_PIN = pattern("upi[- ]?pin|यूपीआई पिन|ইউপিআই পিন");
  private static final Pattern RECEIVE = pattern("receiv|to collect (?:money|your refund)|refund|पैसे पाने|पैसे प्राप्त|টাকা পেতে|taka pete|paise (?:paane|pane)");
  private static final Pattern ENTER = pattern("\\b(?:enter|type|input|key in|submit|share)\\b|दर्ज|डाल|দিন|লিখুন|daalo");
  private static final Pattern PRIZE = pattern("\\b(?:prize|lottery|jackpot|winnings)\\b|इनाम|लॉटरी|পুরস্কার|লটারি");
  private static final Pattern ADVANCE_FEE = pattern("\\b(?:pay|transfer|deposit|send)\\b.{0,45}\\b(?:fee|charge|deposit|tax)\\b|शुल्क (?:दें|भेज)|ফি (?:দিন|পাঠান)");
  private static final Pattern SERVICE = pattern("account|\\bkyc\\b|case|electricity|\\bsim\\b|पैन कार्ड|बिजली|खाता|সিম|অ্যাকাউন্ট");
  private static final Pattern THREAT = pattern("suspend|clos(?:e|ure)|disconn|block|deactivat|cut off|बंद|ब्लॉक|বিচ্ছিন্ন|বন্ধ");
  // Tie expiry to the threatened service. A login code's own expiry is routine.
  private static final Pattern SERVICE_EXPIRY = pattern(
      "(?:account|case|kyc|sim)\\s+(?:(?:will|would|has|is|be|soon|about to)\\s+){0,3}expir"
      + "|(?:खाता|केवाईसी|केस).{0,12}समाप्त|(?:অ্যাকাউন্ট|কেওয়াইসি).{0,12}মেয়াদ শেষ");
  private static final Pattern CALLBACK = pattern("call (?:us|now|this number)|contact (?:this|the following) number|इस नंबर पर|এই নম্বরে");
  private static final Pattern URGENT = pattern("immediately|urgent|within .{0,12}minutes|right now|तुरंत|अभी|এখনই");
  private static final Pattern PAYMENT = pattern("(?:send|transfer|pay) (?:me |us |the )?(?:money|amount|₹|rs\\b|inr\\b)|पैसे (?:भेज|ट्रांसफर)|টাকা পাঠা");
  private static final Pattern PROMOTION = pattern("special offer|exclusive offer|limited time offer|coupon code|sale ends|विशेष ऑफर|বিশেষ অফার");

  private static Pattern pattern(String value) {
    return Pattern.compile(value, Pattern.UNICODE_CASE | Pattern.CASE_INSENSITIVE);
  }

  private static boolean affirmative(Pattern action, String clause) {
    var matches = action.matcher(clause);
    while (matches.find()) {
      String before = clause.substring(Math.max(0, matches.start() - 100), matches.start());
      String after = clause.substring(matches.end(), Math.min(clause.length(), matches.end() + 35));
      if (!NEGATED_BEFORE.matcher(before).find() && !NEGATED_AFTER.matcher(after).find()) return true;
    }
    return false;
  }

  static Set<String> inspect(CharSequence shared) {
    if (shared == null || shared.length() == 0) return Collections.singleton("unclear");
    if (shared.length() > MAX_INPUT) return Collections.singleton("too_long");
    String text = Normalizer.normalize(shared, Normalizer.Form.NFKC)
        .replaceAll("\\p{Cf}", "").toLowerCase(Locale.ROOT);
    String[] clauses = text.split("[.!?;\\n।॥]+\\s+(?=\\S)|[।॥\\n;]|\\b(?:but|however)\\b|लेकिन|কিন্তু");
    Set<String> signals = new LinkedHashSet<>();
    boolean link = LINK.matcher(text).find();
    boolean threat = false;
    boolean callback = false;
    boolean enterCode = false;
    boolean prize = false;
    boolean fee = false;
    for (String clause : clauses) {
      if (CODE.matcher(clause).find()) signals.add("otp_notice");
      if (CODE.matcher(clause).find() && affirmative(DISCLOSE, clause)) signals.add("requests_secret");
      if (CODE.matcher(clause).find() && affirmative(ENTER, clause)) enterCode = true;
      if (REMOTE.matcher(clause).find() && affirmative(INSTALL, clause)) signals.add("remote_access");
      if (UPI_PIN.matcher(clause).find() && RECEIVE.matcher(clause).find() && affirmative(ENTER, clause))
        signals.add("pin_to_receive");
      if (SERVICE.matcher(clause).find() && affirmative(THREAT, clause) || affirmative(SERVICE_EXPIRY, clause)) threat = true;
      if (CALLBACK.matcher(clause).find()) callback = true;
      if (PRIZE.matcher(clause).find()) prize = true;
      if (affirmative(ADVANCE_FEE, clause)) fee = true;
      if (URGENT.matcher(clause).find() && affirmative(PAYMENT, clause)) signals.add("urgent_payment");
      if (PROMOTION.matcher(clause).find()) signals.add("promotion");
    }
    if (enterCode && threat) signals.add("requests_secret");
    if (threat && (link || callback)) signals.add("threat_and_link");
    if (prize && fee) signals.add("prize_fee");
    if (link) signals.add("link");
    if (signals.isEmpty()) signals.add("unclear");
    return signals;
  }
}
