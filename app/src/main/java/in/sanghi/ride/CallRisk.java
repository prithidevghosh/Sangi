package in.sanghi.ride;

/** Offline rules. A telephone number, prefix, accent or caller name is never an input. */
final class CallRisk {
  record Finding(String level, String reason, String advice) {}

  static Finding assess(String carrier, String report) {
    return switch (report) {
      case "share_code" -> new Finding("high", "You said the caller asked for a login or banking code.",
          "Keep the code and PIN private. End the call and contact the organisation using its official app or the number on your card.");
      case "remote_access" -> new Finding("high", "You said the caller asked to control your phone or see your screen.",
          "Decline screen sharing and remote access. End the call and contact the organisation independently.");
      case "threatened_payment" -> new Finding("high", "You said the caller threatened arrest or disconnection unless you paid.",
          "Leave the call and verify the claim independently. If money has already been lost in India, call 1930 promptly.");
      case "money_lost" -> new Finding("high", "You reported sending money to a suspected scammer.",
          "Contact your bank using its official number. In India, call 1930 promptly or visit cybercrime.gov.in.");
      case "otp_notice" -> "failed".equals(carrier)
          ? assess(carrier, "")
          : new Finding("no_signal", "You mentioned receiving a code, without a request to share it.",
              "An OTP arriving by itself cannot identify a scam caller. Keep the code private.");
      case "payment" -> new Finding("caution", "You said the caller asked for money. That alone cannot establish fraud.",
          "Pause the payment. Contact the organisation through its official app or a number you already know.");
      default -> "failed".equals(carrier)
          ? new Finding("caution", "The carrier reported a failed caller-number check.",
              "The displayed number may be spoofed. Avoid sharing codes or paying. Verify through an independent number.")
          : new Finding("no_signal", "No specific scam signal has been identified.", "Caller identity is still unknown. What did the caller ask you to do?");
    };
  }

  private CallRisk() {}
}
