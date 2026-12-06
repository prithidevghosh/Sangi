package in.sanghi.ride;

import static org.junit.Assert.*;
import org.junit.Test;

public class CurrentPickupTest {
  @Test public void recentIndoorEstimateCanBeOfferedForConfirmation() {
    assertTrue(CurrentPickup.acceptable(2500, 22, 0, false));
    assertFalse(CurrentPickup.acceptable(35000, 80, 0, false));
    assertTrue(CurrentPickup.acceptable(35000, 80, 0, true));
    assertFalse(CurrentPickup.acceptable(61000, 20, 0, true));
    assertFalse(CurrentPickup.acceptable(35000, 60, 5, true));
    assertFalse(CurrentPickup.acceptable(1000, Float.NaN, 0, true));
  }

  @Test public void timestampsFromTheWrongClockAreTrustedOnlyForLiveUpdates() {
    assertEquals(200, CurrentPickup.fixAgeMs(500000000, 300000000, 5000, false));
    assertEquals(2000, CurrentPickup.fixAgeMs(500000000, 990000000, 2000, true));
    assertEquals(Long.MAX_VALUE, CurrentPickup.fixAgeMs(500000000, 990000000, 2000, false));
    assertEquals(Long.MAX_VALUE, CurrentPickup.fixAgeMs(500000000, 990000000, -2000, true));
  }
}
