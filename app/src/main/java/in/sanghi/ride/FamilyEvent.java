package in.sanghi.ride;

import android.content.Context;
import androidx.work.Constraints;
import androidx.work.Data;
import androidx.work.NetworkType;
import androidx.work.OneTimeWorkRequest;
import androidx.work.WorkManager;
import androidx.work.Worker;
import androidx.work.WorkerParameters;
import org.json.JSONObject;

/** Queue only category and time, and bind each event to its original family connection. */
public final class FamilyEvent extends Worker {
  public FamilyEvent(Context context, WorkerParameters params) { super(context, params); }

  static void record(Context context, String kind, String action) {
    record(context, kind, action, true);
  }

  static void record(Context context, String kind, String action, boolean verified) {
    record(context, kind, action, verified, null);
  }

  static void record(Context context, String kind, String action, boolean verified, String fraudSignal) {
    String member = context.getSharedPreferences("family", 0).getString("member", "");
    if (member.isEmpty()) return;
    Data data = new Data.Builder().putString("member", member).putString("kind", kind)
        .putString("fraud_signal", fraudSignal).putString("action", action).putBoolean("verified", verified)
        .putLong("at", System.currentTimeMillis() / 1000).build();
    WorkManager.getInstance(context).enqueue(new OneTimeWorkRequest.Builder(FamilyEvent.class)
        .setInputData(data).setConstraints(new Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED).build()).build());
  }

  @Override public Result doWork() {
    Data data = getInputData();
    String member = data.getString("member");
    if (!getApplicationContext().getSharedPreferences("family", 0)
        .getString("member", "").equals(member)) return Result.success();
    try {
      JSONObject event = new JSONObject().put("member", member)
          .put("at", data.getLong("at", 0)).put("kind", data.getString("kind")).put("id", getId().toString());
      if (data.getString("action") != null) event.put("action", data.getString("action")).put("verified", data.getBoolean("verified", true));
      if (data.getString("fraud_signal") != null) event.put("fraud_signal", data.getString("fraud_signal"));
      Backend.request("POST", "/v1/family/activity", event);
      return Result.success();
    } catch (Backend.ResponseError e) {
      return e.status == 429 || e.status >= 500 ? Result.retry() : Result.failure();
    } catch (Exception e) {
      return Result.retry();
    }
  }
}
