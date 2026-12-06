package in.sanghi.ride;
import static org.junit.Assert.assertEquals;
import org.junit.Test;

public class FamilySharingTest {
  @Test public void acceptsGroupedCodeAsPrintedOnDashboard() {
    assertEquals("ABCD2345EFGH", FamilySharing.normalize("abcd-2345 efgh"));
  }
}
