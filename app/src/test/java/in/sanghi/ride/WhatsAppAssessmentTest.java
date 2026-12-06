package in.sanghi.ride;

import static org.junit.Assert.assertEquals;
import org.junit.Test;

public class WhatsAppAssessmentTest {
  @Test public void checksOnlyOnRequest() {
    org.junit.Assert.assertTrue(WhatsAppAssessment.wantsCheck("Is this real or fraud?"));
    org.junit.Assert.assertTrue(WhatsAppAssessment.wantsCheck("यह असली है?"));
    org.junit.Assert.assertFalse(WhatsAppAssessment.wantsCheck("Call my son"));
    org.junit.Assert.assertFalse(WhatsAppAssessment.wantsCheck("Cancel the check"));
  }

  @Test public void masksSelectedNumbersAndUrlsBeforeGemini() {
    assertEquals("OTP [number]. Pay [address] at [link]", WhatsAppAssessment.redact(
        "OTP १२३४. Pay someone@upi at https://example.invalid/pay?q=1234"));
  }
}
