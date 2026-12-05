package in.sanghi.ride;

import java.text.Normalizer;
import java.util.*;
import java.util.regex.Pattern;

/**
 * A conservative second check on a model's booking tool call. Unsupported replies cause another
 * question.
 */
final class Approval {
  private static final Pattern SEPARATORS = Pattern.compile("[\\p{P}\\p{Z}\\s]+");
  private static final Set<String> YES =
      Set.of(
          "yes",
          "yes please",
          "yes book it",
          "book it",
          "book",
          "confirm",
          "go ahead",
          "haan",
          "han",
          "haan ji",
          "haan book karo",
          "book karo",
          "हाँ",
          "हां",
          "हाँ जी",
          "हां जी",
          "हाँ बुक करो",
          "हां बुक करो",
          "बुक करो",
          "कर दो",
          "जी हाँ",
          "हो",
          "होय",
          "हो करा",
          "હા",
          "હા કરો",
          "হ্যাঁ",
          "হ্যাঁ করুন",
          "হ্যাঁ বুক করো",
          "হয়",
          "হয়",
          "হয় কৰক",
          "ହଁ",
          "ହଁ କରନ୍ତୁ",
          "ਹਾਂ",
          "ਹਾਂ ਜੀ",
          "हाँ गर्नुहोस्",
          "ஆம்",
          "ஆமாம்",
          "சரி",
          "అవును",
          "అవునండి",
          "ಹೌದು",
          "ಹೌದು ಮಾಡಿ",
          "അതെ",
          "ശരി",
          "ہاں",
          "جی ہاں",
          "ها",
          "ها بلڪل",
          "ja",
          "oui",
          "sí",
          "si",
          "sim",
          "да",
          "はい",
          "네",
          "نعم",
          "是",
          "对");

  static String normal(String v) {
    return SEPARATORS
        .matcher(Normalizer.normalize(v, Normalizer.Form.NFC).toLowerCase(Locale.ROOT))
        .replaceAll(" ")
        .trim();
  }

  static String digitsOnly(String transcript) {
    String input = normal(transcript).replace(" ", "");
    if (input.codePointCount(0, input.length()) != 2) return "";
    StringBuilder out = new StringBuilder();
    for (int cp : input.codePoints().toArray()) {
      int d = Character.digit(cp, 10);
      if (d < 0) return "";
      out.append(d);
    }
    return out.toString();
  }

  static boolean positive(String transcript) {
    return YES.contains(normal(transcript));
  }
}
