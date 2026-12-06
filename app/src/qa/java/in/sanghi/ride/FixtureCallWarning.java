package in.sanghi.ride;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Delivers a fixed call report to the QA process while the simulated Uber screen stays visible. */
public final class FixtureCallWarning extends BroadcastReceiver {
  @Override public void onReceive(Context context, Intent intent) {
    CallProtection.report(context, "share_code");
  }
}
