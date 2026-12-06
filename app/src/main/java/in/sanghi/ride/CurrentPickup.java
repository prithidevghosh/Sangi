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
  private boolean resolving, allowEstimate;
  private Location candidate;
  private boolean candidateWasLive;
  private final Runnable useEstimate = () -> {
    allowEstimate = true;
    if (candidate != null) consider(candidate, candidateWasLive);
  };

  private void trace(String phase, Location fix, long ageMs) {
    var voice = Voice.active;
    if (voice == null || voice.live == null) return;
    var data = RideFlow.json("phase", phase);
    if (fix != null) data = RideFlow.json("phase", phase, "source", fix.getProvider(),
        "accuracyMetres", Math.round(fix.getAccuracy()), "ageMs", ageMs);
    voice.live.trace.event("pickup_location", data);
  }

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
    request.main.postDelayed(request.timeout, 10000);
    request.main.postDelayed(useEstimate, 2000);
    boolean listening = false;
    var providers = new java.util.ArrayList<String>();
    if (Build.VERSION.SDK_INT >= 31) providers.add(LocationManager.FUSED_PROVIDER);
    providers.add(LocationManager.GPS_PROVIDER);
    providers.add(LocationManager.NETWORK_PROVIDER);
    for (String provider : providers) {
      try {
        if (!locations.isProviderEnabled(provider)) continue;
        locations.requestLocationUpdates(provider, 0, 0, this);
        listening = true;
        consider(locations.getLastKnownLocation(provider), false);
        if (resolving) return;
      } catch (IllegalArgumentException | SecurityException ignored) { }
    }
    if (!listening) request.complete("", NO_FIX);
  }

  static long fixAgeMs(long elapsedNs, long fixNs, long wallAgeMs, boolean live) {
    if (fixNs > 0 && fixNs <= elapsedNs) return (elapsedNs - fixNs) / 1_000_000L;
    // Some devices put a wall-clock timestamp in the elapsed-time field.
    return live && wallAgeMs >= -1000 ? Math.max(0, wallAgeMs) : Long.MAX_VALUE;
  }

  static boolean acceptable(long ageMs, float accuracy, float speed, boolean estimate) {
    if (ageMs < 0 || ageMs > (estimate ? 60000 : 15000) || !(accuracy > 0)) return false;
    // An older estimate is useful as a nearby suggestion only while it is still local.
    double uncertainty = accuracy + ageMs / 1000d * Math.max(0, speed);
    return uncertainty <= (estimate ? 150 : 65);
  }

  private long age(Location fix, boolean live) {
    return fixAgeMs(SystemClock.elapsedRealtimeNanos(), fix.getElapsedRealtimeNanos(),
        System.currentTimeMillis() - fix.getTime(), live);
  }

  private void consider(Location fix, boolean live) {
    if (fix == null || resolving || pending != request || !fix.hasAccuracy()) return;
    long ageMs = age(fix, live);
    float speed = fix.hasSpeed() ? fix.getSpeed() : 0;
    trace(live ? "update" : "cached", fix, ageMs);
    if (!acceptable(ageMs, fix.getAccuracy(), speed, true)) return;
    boolean precise = acceptable(ageMs, fix.getAccuracy(), speed, false);
    if (!precise && !allowEstimate) {
      if (candidate == null || !acceptable(age(candidate, candidateWasLive), candidate.getAccuracy(),
          candidate.hasSpeed() ? candidate.getSpeed() : 0, true) || fix.getAccuracy() <= candidate.getAccuracy()) {
        candidate = fix;
        candidateWasLive = live;
      }
      return;
    }
    resolving = true;
    stopUpdates();
    trace(precise ? "precise_fix" : "nearby_estimate", fix, ageMs);
    final var job = request;
    job.main.removeCallbacks(job.timeout);
    // Uber can look up a pin when the system geocoder is absent, slow or offline.
    String pin = String.format(Locale.ROOT, "%.5f, %.5f", fix.getLatitude(), fix.getLongitude());
    Runnable usePin = () -> {
      if (pending != job) return;
      trace("search_pin_in_uber", null, 0);
      job.complete(pin, "");
    };
    job.main.postDelayed(usePin, 3000);
    new Thread(() -> {
      String street = nearbyStreet(fix);
      job.main.post(() -> {
        job.main.removeCallbacks(usePin);
        if (pending != job) return;
        if (street.isEmpty()) usePin.run();
        else {
          trace("search_street_in_uber", null, 0);
          job.complete(street, "");
        }
      });
    }, "pickup-geocoder").start();
  }

  @Override public void onLocationChanged(Location fix) { consider(fix, true); }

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
    if (request != null) request.main.removeCallbacks(useEstimate);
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
