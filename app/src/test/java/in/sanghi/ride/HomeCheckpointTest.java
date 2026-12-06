package in.sanghi.ride;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import org.junit.Test;

public class HomeCheckpointTest {
  @Test public void clearingRequiresTheSameReviewedAttemptAndNoVoiceSession() {
    assertFalse(Home.canClearCheckpoint("", "new-attempt", false));
    assertFalse(Home.canClearCheckpoint("older", "newer", false));
    assertFalse(Home.canClearCheckpoint("reviewed", "reviewed", true));
    assertTrue(Home.canClearCheckpoint("reviewed", "reviewed", false));
    assertTrue(Home.canClearCheckpoint("", "", false));
  }
}
