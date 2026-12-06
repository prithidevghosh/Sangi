package in.sanghi.ride;

import static org.junit.Assert.assertEquals;
import org.junit.Test;

public class WhatsAppAssessmentTest {
  @Test public void masksSelectedNumbersAndUrlsBeforeGemini() {
    assertEquals("OTP [number]. Pay [address] at [link]", WhatsAppAssessment.redact(
        "OTP १२३४. Pay someone@upi at https://example.invalid/pay?q=1234"));
  }
}
