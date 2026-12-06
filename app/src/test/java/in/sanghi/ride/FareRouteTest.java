package in.sanghi.ride;

import static org.junit.Assert.assertEquals;
import org.junit.Test;

public class FareRouteTest {
  @Test public void matchesTheBridgeSpellingObservedOnBothUberScreens() {
    String selected = "Marathahalli Bridge · Bengaluru, Karnataka, India";
    assertEquals("Main Road", RideAccess.Screen.pickupFromRoute("Main Road to Marathalli Bridge", selected));
    assertEquals("Main Road", RideAccess.Screen.pickupFromRoute("Main Road to Marathahalli Bridge", selected));
    assertEquals("", RideAccess.Screen.pickupFromRoute("Main Road to Marathalli Multiplex", selected));
    assertEquals("", RideAccess.Screen.pickupFromRoute("Main Road to Marathalli Bridge", "Marathahalli Bridge · Other City"));
    assertEquals(RideAccess.Screen.farePlaceName("Marathalli Bridge"), RideAccess.Screen.farePlaceName(selected));
  }
}
