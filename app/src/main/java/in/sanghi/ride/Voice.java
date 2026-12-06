package in.sanghi.ride;

import android.app.*;
import android.content.*;
import android.os.*;

public final class Voice extends Service {
  static Voice active;
  volatile String caption = "Connecting · you can start speaking";
  final VoiceSpectrum micSpectrum = new VoiceSpectrum(16000);
  final VoiceSpectrum outputSpectrum = new VoiceSpectrum(24000);
  LiveSession live;
  RideFlow flow;

  public IBinder onBind(Intent i) {
    return null;
  }

  public int onStartCommand(Intent intent, int flags, int id) {
    if (intent != null && "STOP".equals(intent.getAction())) {
      if (live != null) live.endReason = "user_stop";
      stopSelf();
      return START_NOT_STICKY;
    }
    if (!FamilySharing.linked(this)) { stopSelf(); return START_NOT_STICKY; }
    if (live != null) return START_NOT_STICKY;
    var nm = getSystemService(NotificationManager.class);
    nm.createNotificationChannel(
        new NotificationChannel("talk", "Voice session", NotificationManager.IMPORTANCE_LOW));
    var stop =
        PendingIntent.getService(
            this, 1, new Intent(this, Voice.class).setAction("STOP"), PendingIntent.FLAG_IMMUTABLE);
    var home =
        PendingIntent.getActivity(
            this, 2, getPackageManager().getLaunchIntentForPackage(getPackageName()), PendingIntent.FLAG_IMMUTABLE);
    startForeground(
        7,
        new Notification.Builder(this, "talk")
            .setContentTitle("Sangi is listening")
            .setContentText("Tap to return to your conversation")
            .setSmallIcon(R.drawable.mark)
            .setOngoing(true)
            .setContentIntent(home)
            .addAction(new Notification.Action.Builder(null, "Stop", stop).build())
            .build());
    active = this;
    flow = new RideFlow(this);
    flow.prefs.edit().remove("voiceNotice").apply();
    live = new LiveSession(this, flow);
    live.open();
    return START_NOT_STICKY;
  }

  public void onDestroy() {
    if (live != null) live.close();
    active = null;
    stopForeground(STOP_FOREGROUND_REMOVE);
    super.onDestroy();
  }
}
