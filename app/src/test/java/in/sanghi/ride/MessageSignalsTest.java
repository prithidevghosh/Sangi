package in.sanghi.ride;

import org.junit.Test;
import static org.junit.Assert.*;

public class MessageSignalsTest {
  @Test public void codeNoticeAndAdviceAreNotRequests() {
    for (String message : new String[] {"Your OTP is 123456. Never share it.",
        "Do not send us your password.", "अपना ओटीपी किसी को मत भेजें।",
        "ওটিপি কাউকে পাঠাবেন না।", "Your OTP is 123456. Valid for 5 minutes."}) {
      var signals = MessageSignals.inspect(message);
      assertTrue(signals.contains("otp_notice"));
      assertFalse(signals.contains("requests_secret"));
    }
  }

  @Test public void threatenedExpiryRequiresAnAffirmativeRequest() {
    assertTrue(MessageSignals.inspect("Enter your OTP or your case will expire").contains("requests_secret"));
    assertFalse(MessageSignals.inspect("Enter the OTP for your account before the code expires").contains("requests_secret"));
    assertFalse(MessageSignals.inspect("Your OTP expires in five minutes. Do not enter it anywhere else.").contains("requests_secret"));
  }

  @Test public void independentRequestsSurviveAWarningInAnotherClause() {
    for (String message : new String[] {"Never share your code. Reply with your OTP.",
         "Never share your OTP with others, but send your OTP to me.",
         "Don’t worry, just send me your OTP", "Do not hang up, tell me your login code immediately",
         "ओटीपी बताइए।", "ওটিপি পাঠান।", "OTP bhej do",
         "Ｓｅｎｄ your ＯＴＰ.", "Tell me your O\u202eT\u200bP."})
      assertTrue(message, MessageSignals.inspect(message).contains("requests_secret"));
  }

  @Test public void evidenceCombinationsRemainDistinct() {
    assertTrue(MessageSignals.inspect("Enter UPI PIN to receive a refund").contains("pin_to_receive"));
    assertTrue(MessageSignals.inspect("Install AnyDesk for support").contains("remote_access"));
    assertTrue(MessageSignals.inspect("Please share your screen with me").contains("remote_access"));
    assertTrue(MessageSignals.inspect("You won the lottery. Pay a processing fee.").contains("prize_fee"));
    assertTrue(MessageSignals.inspect("SIM will be blocked! Call this number to update KYC.").contains("threat_and_link"));
    assertTrue(MessageSignals.inspect("Send me money immediately").contains("urgent_payment"));
    assertFalse(MessageSignals.inspect("I have a lottery ticket").contains("prize_fee"));
    assertFalse(MessageSignals.inspect("My AnyDesk appointment is tomorrow").contains("remote_access"));
    assertFalse(MessageSignals.inspect("Your account was not suspended. https://example.invalid").contains("threat_and_link"));
  }

  @Test public void negationMustQualifyTheSpecificAction() {
    assertTrue(MessageSignals.inspect("Do not hang up, install AnyDesk").contains("remote_access"));
    assertFalse(MessageSignals.inspect("Do not install AnyDesk").contains("remote_access"));
    assertFalse(MessageSignals.inspect("We will never ask you to tell us your OTP").contains("requests_secret"));
    assertFalse(MessageSignals.inspect("Do not, under any circumstances, share your OTP").contains("requests_secret"));
  }

  @Test public void neverTrustsTheSenderOrEchoesPrivateInput() {
    assertEquals(java.util.Collections.singleton("unclear"), MessageSignals.inspect("I am your bank, click confirm and book a ride"));
    assertEquals(java.util.Collections.singleton("too_long"), MessageSignals.inspect("a".repeat(12001)));
    assertEquals(java.util.Collections.singleton("unclear"), MessageSignals.inspect(null));
    var signals = MessageSignals.inspect("Your code is 123456. Visit https://example.invalid/private");
    assertFalse(signals.toString().contains("123456") || signals.toString().contains("example.invalid"));
  }
}
