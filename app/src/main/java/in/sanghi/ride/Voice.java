package in.sanghi.ride;

import android.app.*;
import android.content.*;
import android.os.*;

public final class Voice extends Service {
  static Voice active;
  String caption = "Connecting to Gemini…";
  LiveSession live;
  RideFlow flow;

  public IBinder onBind(Intent i) {
    return null;
  }

  public int onStartCommand(Intent intent, int flags, int id) {
    if (intent != null && "STOP".equals(intent.getAction())) {
      stopSelf();
      return START_NOT_STICKY;
    }
    if (live != null) return START_NOT_STICKY;
    var nm = getSystemService(NotificationManager.class);
    nm.createNotificationChannel(
        new NotificationChannel("talk", "Voice session", NotificationManager.IMPORTANCE_LOW));
    var stop =
        PendingIntent.getService(
            this, 1, new Intent(this, Voice.class).setAction("STOP"), PendingIntent.FLAG_IMMUTABLE);
    var home =
        PendingIntent.getActivity(
            this, 2, new Intent(this, Home.class), PendingIntent.FLAG_IMMUTABLE);
    startForeground(
        7,
        new Notification.Builder(this, "talk")
            .setContentTitle("Sanghi is listening")
            .setContentText("Voice assistance for your Uber ride")
            .setSmallIcon(R.drawable.mark)
            .setOngoing(true)
            .setContentIntent(home)
            .addAction(new Notification.Action.Builder(null, "Stop", stop).build())
            .build());
    active = this;
    flow = new RideFlow(this);
    String key = Vault.read(this);
    if (key.isEmpty()) {
      flow.message("Add your Gemini API key in Settings.");
      stopSelf();
      return START_NOT_STICKY;
    }
    live = new LiveSession(this, flow);
    live.open(key);
    return START_NOT_STICKY;
  }

  public void onDestroy() {
    if (live != null) live.close();
    active = null;
    stopForeground(STOP_FOREGROUND_REMOVE);
    super.onDestroy();
  }
}
