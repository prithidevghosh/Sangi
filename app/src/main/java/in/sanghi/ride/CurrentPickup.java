package in.sanghi.ride;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.*;
import android.os.*;
import android.view.Gravity;
import android.widget.TextView;
import java.io.IOException;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.function.BiConsumer;

/** One foreground location request for an explicitly requested pickup. */
public final class CurrentPickup extends Activity implements LocationListener {
  private static final String FINE = Manifest.permission.ACCESS_FINE_LOCATION;
  private static final String COARSE = Manifest.permission.ACCESS_COARSE_LOCATION;
  private static final String NO_FIX = "I couldn't get a precise pickup. What nearby landmark should Uber use?";
  private static final String PERMISSION = "Precise location permission is needed. You can allow it in Sangi’s Android permissions or say a nearby landmark.";
  private static Request pending;

  static final class Request {
    final String id = UUID.randomUUID().toString();
    final Handler main = new Handler(Looper.getMainLooper());
    final Runnable timeout = () -> complete("", NO_FIX);
    final BiConsumer<String, String> result;
    CurrentPickup activity;

    Request(BiConsumer<String, String> result) { this.result = result; }

    void start(Context context) {
      if (pending != null) pending.close();
      pending = this;
      var manager = context.getSystemService(LocationManager.class);
      if (manager == null || !manager.isLocationEnabled()) {
        complete("", "Phone Location is off. Turn it on or say a nearby pickup landmark.");
        return;
      }
      main.postDelayed(timeout, 45000);
      try {
        context.startActivity(new Intent(context, CurrentPickup.class)
            .putExtra("request", id).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
      } catch (RuntimeException e) { complete("", NO_FIX); }
    }

    void complete(String address, String reason) {
      if (pending != this) return;
      close();
      result.accept(address, reason);
    }

    void close() {
      if (pending == this) pending = null;
      main.removeCallbacks(timeout);
      if (activity != null) {
        activity.stopUpdates();
        activity.finish();
        activity = null;
      }
    }
  }

  private Request request;
  private LocationManager locations;
  private boolean resolving;

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    request = pending;
    if (request == null || !request.id.equals(getIntent().getStringExtra("request"))) {
      finish();
      return;
    }
    request.activity = this;
    var label = new TextView(this);
    label.setText("Finding your pickup…");
    label.setTextSize(24);
    label.setGravity(Gravity.CENTER);
    setContentView(label);
    locations = getSystemService(LocationManager.class);
    if (checkSelfPermission(FINE) == PackageManager.PERMISSION_GRANTED) findFix();
    else requestPermissions(new String[]{COARSE, FINE}, 1);
  }

  @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
    super.onRequestPermissionsResult(code, names, grants);
    if (pending != request || request == null) return;
    if (checkSelfPermission(FINE) == PackageManager.PERMISSION_GRANTED) findFix();
    else request.complete("", PERMISSION);
  }

  private void findFix() {
    request.main.removeCallbacks(request.timeout);
    request.main.postDelayed(request.timeout, 16000);
    boolean listening = false;
    for (String provider : List.of(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)) {
      try {
        if (!locations.isProviderEnabled(provider)) continue;
        locations.requestLocationUpdates(provider, 0, 0, this);
        listening = true;
        var last = locations.getLastKnownLocation(provider);
        if (usable(last, false)) { onLocationChanged(last); return; }
      } catch (IllegalArgumentException | SecurityException ignored) { }
    }
    if (!listening) request.complete("", NO_FIX);
  }

  private static boolean usable(Location fix, boolean liveUpdate) {
    if (fix == null || !fix.hasAccuracy() || !(fix.getAccuracy() > 0 && fix.getAccuracy() <= 65)) return false;
    long age = SystemClock.elapsedRealtimeNanos() - fix.getElapsedRealtimeNanos();
    if (age >= 0) return age <= 15000000000L;
    // Some GPS HALs put a wall-clock timestamp in the elapsed-time field.
    // Only accept such a fix from an active listener and independently check its age.
    long wallAge = System.currentTimeMillis() - fix.getTime();
    return liveUpdate && wallAge >= -1000 && wallAge <= 15000;
  }

  @Override public void onLocationChanged(Location fix) {
    if (resolving || pending != request || !usable(fix, true)) return;
    resolving = true;
    stopUpdates();
    final var job = request;
    new Thread(() -> {
      String street = nearbyStreet(fix);
      job.main.post(() -> job.complete(street, "I found your location, but could not identify a nearby street. What pickup landmark should I use?"));
    }, "pickup-geocoder").start();
  }

  private String nearbyStreet(Location fix) {
    try {
      if (!Geocoder.isPresent()) return "";
      var addresses = new Geocoder(getApplicationContext(), Locale.getDefault())
          .getFromLocation(fix.getLatitude(), fix.getLongitude(), 4);
      if (addresses == null) return "";
      for (Address a : addresses) {
        String line = a.getAddressLine(0);
        if (line == null || line.trim().length() < 2 || line.length() > 220 ||
            (a.getThoroughfare() == null && a.getPremises() == null && a.getSubThoroughfare() == null)) continue;
        if (!a.hasLatitude() || !a.hasLongitude()) continue;
        float[] distance = new float[1];
        Location.distanceBetween(fix.getLatitude(), fix.getLongitude(), a.getLatitude(), a.getLongitude(), distance);
        if (distance[0] <= 100) return line.trim();
      }
    } catch (RuntimeException | IOException ignored) { }
    return "";
  }

  private void stopUpdates() {
    if (locations != null) locations.removeUpdates(this);
  }
  @Override public void onProviderEnabled(String p) { }
  @Override public void onProviderDisabled(String p) { }
  @Override public void onStatusChanged(String p, int status, Bundle extras) { }
  @Override public void onDestroy() {
    if (request != null && pending == request && request.activity == this) request.complete("", NO_FIX);
    stopUpdates();
    super.onDestroy();
  }
}
