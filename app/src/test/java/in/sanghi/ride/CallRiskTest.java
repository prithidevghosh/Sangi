package in.sanghi.ride;

import org.junit.Test;
import static org.junit.Assert.*;

public class CallRiskTest {
  @Test public void unavailableCarrierAndUnknownCallerNeverImplyScamOrSafety() {
    for (String carrier : new String[]{"", "unavailable", "passed"}) {
      var finding = CallRisk.assess(carrier, "unsure");
      assertEquals("no_signal", finding.level());
      assertTrue(finding.advice().contains("identity is still unknown"));
    }
  }

  @Test public void failedCallerVerificationIsAWarningRatherThanProof() {
    var finding = CallRisk.assess("failed", "");
    assertEquals("caution", finding.level());
    assertTrue(finding.reason().contains("carrier"));
    assertTrue(finding.advice().contains("may be spoofed"));
  }

  @Test public void ordinaryOtpDeliveryAndRequestingTheOtpAreDifferent() {
    assertEquals("no_signal", CallRisk.assess("unavailable", "otp_notice").level());
    for (String carrier : new String[]{"failed", "passed", "unavailable"}) {
      for (String report : new String[]{"share_code", "remote_access", "threatened_payment", "money_lost"}) {
        var finding = CallRisk.assess(carrier, report);
        assertEquals("high", finding.level());
        assertTrue(finding.reason().startsWith("You "));
      }
    }
  }

  @Test public void vaguePaymentAndReportedFinancialLossHaveSeparateGuidance() {
    assertEquals("caution", CallRisk.assess("passed", "payment").level());
    assertTrue(CallRisk.assess("unavailable", "money_lost").advice().contains("1930"));
  }

  @Test public void savedAdviceDoesNotFreezeNewRidesAndAnActiveCallAlwaysStopsPayment() {
    assertEquals(CallProtection.RideCheck.READY, CallProtection.rideCheck(false, "", ""));
    assertEquals(CallProtection.RideCheck.READY, CallProtection.rideCheck(false, "older", "older"));
    assertEquals(CallProtection.RideCheck.REVIEW_AGAIN, CallProtection.rideCheck(false, "older", "new"));
    assertEquals(CallProtection.RideCheck.ACTIVE_CALL, CallProtection.rideCheck(true, "older", "older"));
    assertEquals(CallProtection.RideCheck.ACTIVE_CALL, CallProtection.rideCheck(true, "", ""));
  }
}
