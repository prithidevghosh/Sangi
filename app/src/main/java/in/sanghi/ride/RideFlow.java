package in.sanghi.ride;

import android.content.*;
import android.os.*;
import java.util.*;
import java.util.function.*;
import org.json.*;

final class RideFlow {
  enum Stage {
    IDLE,
    SEARCHING,
    DESTINATIONS,
    SELECTING,
    REVIEW,
    SUBMITTING,
    UNCERTAIN,
    REQUESTED
  }

  interface Reply {
    void send(JSONObject data);
  }

  final Context ctx;
  final Handler loop = new Handler(Looper.getMainLooper());
  final SharedPreferences prefs;
  Stage stage;
  int generation;
  String query = "", preferred = "", chosen = "", pickup = "", fare = "", product = "", ticket = "";
  List<String> shown = List.of();
  long deadline;
  boolean duplicateName;

  static JSONObject json(Object... pairs) {
    JSONObject o = new JSONObject();
    try {
      for (int i = 0; i < pairs.length; i += 2) o.put((String) pairs[i], pairs[i + 1]);
    } catch (JSONException e) {
      throw new IllegalArgumentException(e);
    }
    return o;
  }

  RideFlow(Context c) {
    ctx = c;
    prefs = c.getSharedPreferences("ride", 0);
    stage = prefs.getBoolean("pending", false) ? Stage.UNCERTAIN : Stage.IDLE;
  }

  void message(String m) {
    prefs.edit().putString("message", m).apply();
  }

  void pause() {
    generation++;
    ticket = "";
    if (prefs.getBoolean("pending", false)) stage = Stage.UNCERTAIN;
    else stage = Stage.IDLE;
  }

  void finishError(Reply cb, String why) {
    generation++;
    ticket = "";
    stage = prefs.getBoolean("pending", false) ? Stage.UNCERTAIN : Stage.IDLE;
    message(why);
    cb.send(json("ok", false, "message", why, "state", stage.name()));
  }

  void await(long ms, BooleanSupplier step, Runnable timeout) {
    int token = generation;
    long end = SystemClock.elapsedRealtime() + ms;
    loop.post(
        new Runnable() {
          public void run() {
            if (token != generation) return;
            try {
              if (step.getAsBoolean()) return;
            } catch (RuntimeException transientView) {
              timeout.run();
              return;
            }
            if (SystemClock.elapsedRealtime() >= end) {
              timeout.run();
              return;
            }
            loop.postDelayed(this, 280);
          }
        });
  }

  RideAccess.Screen screen() {
    var a = RideAccess.current;
    return a == null ? null : a.screen();
  }

  String nonce() {
    return UUID.randomUUID().toString();
  }

  void handle(String name, JSONObject a, boolean heard, Reply cb) {
    switch (name) {
      case "search_destination" -> {
        if (!heard) {
          cb.send(json("ok", false, "message", "Wait for the rider to speak."));
          return;
        }
        search(a.optString("address").trim(), a.optString("vehicle").trim(), cb);
      }
      case "confirm_destination" -> select(a, heard, cb);
      case "book_ride" -> book(a, heard, cb);
      case "ride_status" -> status(cb);
      case "stop_task" -> {
        pause();
        String m =
            prefs.getBoolean("pending", false)
                ? "Stopped assisting. Check the existing request in Uber."
                : "Stopped. No booking tap was sent.";
        message(m);
        cb.send(json("ok", true, "message", m));
      }
      default -> cb.send(json("ok", false, "message", "Unknown tool."));
    }
  }

  void search(String address, String vehicle, Reply cb) {
    if (prefs.getBoolean("pending", false)) {
      cb.send(
          json(
              "ok",
              false,
              "message",
              "A prior booking tap is unresolved. Check its status in Uber first."));
      return;
    }
    if (address.length() < 2 || address.length() > 220) {
      cb.send(json("ok", false, "message", "Ask for a more specific destination."));
      return;
    }
    if (RideAccess.current == null) {
      finishError(cb, "Enable Sanghi ride assistance in Android Settings.");
      return;
    }
    generation++;
    ticket = "";
    stage = Stage.SEARCHING;
    query = address;
    preferred = vehicle;
    chosen = "";
    var launch = ctx.getPackageManager().getLaunchIntentForPackage(BuildConfig.RIDE_PACKAGE);
    if (launch == null) {
      finishError(cb, "Install Uber and sign in before requesting a ride.");
      return;
    }
    if (screen() == null) ctx.startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    message("Looking in Uber for “" + address + "”…");
    final boolean[] opened = {false}, typed = {false};
    final String[] previous = {""}, stable = {""};
    final long[] first = {0}, wrote = {0};
    await(
        20000,
        () -> {
          var s = screen();
          if (s == null) return false;
          var field = s.dropField();
          if (field == null) {
            if (!opened[0]) {
              var to =
                  s.button(
                      "(?:Where to\\??|Enter (?:a )?destination|Search destination|Change"
                          + " destination)(?: · .*?)?");
              if (to != null) opened[0] = to.tap();
            }
            return false;
          }
          if (!typed[0]) {
            previous[0] = labels(s.options(address)).toString();
            if (address.contentEquals(RideAccess.str(field.getText()))) previous[0] = "";
            typed[0] = s.setAddress(field, address);
            wrote[0] = SystemClock.elapsedRealtime();
            return false;
          }
          if (!address.equals(RideAccess.str(field.getText()))
              || SystemClock.elapsedRealtime() - wrote[0] < 650) return false;
          var opts = labels(s.options(address));
          String key = opts.toString();
          if (opts.isEmpty() || key.equals(previous[0])) return false;
          if (!key.equals(stable[0])) {
            stable[0] = key;
            first[0] = SystemClock.elapsedRealtime();
            return false;
          }
          if (SystemClock.elapsedRealtime() - first[0] < 550) return false;
          shown = opts;
          ticket = nonce();
          stage = Stage.DESTINATIONS;
          message("Is this your destination?\n" + String.join("\n", shown));
          cb.send(
              json(
                  "ok",
                  true,
                  "state",
                  "choose_destination",
                  "ticket",
                  ticket,
                  "options",
                  new JSONArray(shown),
                  "instruction",
                  "Read these exact Uber dropdown addresses and ask which destination is correct."
                      + " Wait for the rider."));
          return true;
        },
        () ->
            finishError(
                cb,
                "Uber’s address suggestions weren’t readable. Check the Uber screen or try a more"
                    + " specific address."));
  }

  static List<String> labels(List<RideAccess.Row> opts) {
    List<String> l = new ArrayList<>();
    for (var r : opts) l.add(r.label);
    return l;
  }

  boolean guard(Stage want, JSONObject a, boolean heard, Reply cb) {
    if (stage != want || !heard || ticket.isEmpty() || !ticket.equals(a.optString("ticket"))) {
      cb.send(
          json(
              "ok",
              false,
              "message",
              "A current review and a new spoken user answer are required."));
      return false;
    }
    return true;
  }

  void select(JSONObject a, boolean heard, Reply cb) {
    if (!guard(Stage.DESTINATIONS, a, heard, cb)) return;
    int i = a.optInt("number", 0) - 1;
    if (i < 0 || i >= shown.size()) {
      cb.send(json("ok", false, "message", "Ask the user to choose a listed number."));
      return;
    }
    var s = screen();
    if (s == null
        || s.dropField() == null
        || !query.equals(RideAccess.str(s.dropField().getText()))) {
      finishError(cb, "Uber’s destination screen changed. Search again.");
      return;
    }
    var options = s.options(query);
    chosen = shown.get(i);
    duplicateName =
        shown.stream()
                .filter(x -> x.split(" · ")[0].equalsIgnoreCase(chosen.split(" · ")[0]))
                .count()
            > 1;
    if (!labels(options).equals(shown) || !options.get(i).tap()) {
      finishError(cb, "The addresses changed. Ask me to search again.");
      return;
    }
    stage = Stage.SELECTING;
    ticket = "";
    final String[] selected = {""};
    await(
        15000,
        () -> {
          var view = screen();
          if (view == null || !view.showsDestination(chosen, duplicateName)) return false;
          var offers = view.offers();
          if (offers.isEmpty()) return false;
          var offer = choose(offers, preferred);
          if (offer == null) {
            finishError(
                cb,
                "That ride type isn’t available. Uber shows "
                    + offers.stream()
                        .map(o -> o.product())
                        .collect(java.util.stream.Collectors.joining(", ")));
            return true;
          }
          if (view.pickup().isBlank() || view.commit() == null) return false;
          if (!selectedFor(view, offer)) {
            if (selected[0].isEmpty()) {
              selected[0] = offer.product();
              offer.row().tap();
            }
            return false;
          }
          product = offer.product();
          fare = offer.fare();
          pickup = view.pickup();
          ticket = nonce();
          deadline = SystemClock.elapsedRealtime() + 90000;
          stage = Stage.REVIEW;
          message(product + " · " + fare + "\n" + pickup + " → " + chosen);
          cb.send(
              json(
                  "ok",
                  true,
                  "state",
                  "review",
                  "ticket",
                  ticket,
                  "pickup",
                  pickup,
                  "destination",
                  chosen,
                  "vehicle",
                  product,
                  "fare",
                  fare,
                  "instruction",
                  "Read all four details aloud, ask whether to book, and wait for a fresh yes."
                      + " Never infer it from the earlier destination selection."));
          return true;
        },
        () ->
            finishError(
                cb,
                "I couldn’t verify the pickup, destination, selected vehicle and fare together."
                    + " Please review them in Uber."));
  }

  static RideAccess.Screen.Offer choose(List<RideAccess.Screen.Offer> list, String desired) {
    String want = RideAccess.norm(desired).replace(" ", "");
    if (!want.isEmpty())
      for (var offer : list) {
        String v = RideAccess.norm(offer.product()).replace(" ", "");
        if (v.equals(want) || v.equals("uber" + want)) return offer;
      }
    if (!want.isEmpty()) return null;
    for (var offer : list)
      if (RideAccess.norm(offer.product()).replace(" ", "").equals("ubergo")) return offer;
    return list.get(0);
  }

  boolean selectedFor(RideAccess.Screen s, RideAccess.Screen.Offer o) {
    var b = s.commit();
    if (b == null) return false;
    var named = RideAccess.Screen.PRODUCT.matcher(b.label);
    if (named.find())
      return RideAccess.norm(named.group())
          .replace(" ", "")
          .equals(RideAccess.norm(o.product()).replace(" ", ""));
    return o.row().action.isSelected() || o.row().action.isChecked();
  }

  void book(JSONObject a, boolean heard, Reply cb) {
    if (!guard(Stage.REVIEW, a, heard, cb)) return;
    var s = screen();
    var o = s == null ? null : choose(s.offers(), product);
    if (o == null
        || !selectedFor(s, o)
        || !s.showsDestination(chosen, duplicateName)
        || !pickup.equals(s.pickup())
        || SystemClock.elapsedRealtime() > deadline) {
      finishError(cb, "The route or ride review changed or expired. Please review the trip again.");
      return;
    }
    if (!fare.equals(o.fare())) {
      fare = o.fare();
      ticket = nonce();
      deadline = SystemClock.elapsedRealtime() + 90000;
      message("Fare changed to " + fare + ". A new yes is needed.");
      cb.send(
          json(
              "ok",
              false,
              "state",
              "review",
              "ticket",
              ticket,
              "pickup",
              pickup,
              "destination",
              chosen,
              "vehicle",
              product,
              "fare",
              fare,
              "instruction",
              "Fare changed. Read the updated quote. Wait for a new spoken yes."));
      return;
    }
    // Commit locally before a click. A crash or timeout must never replay an irreversible tap.
    if (!prefs
        .edit()
        .putBoolean("pending", true)
        .putString("message", "Booking sent or pending. Check Uber before trying again.")
        .commit()) {
      finishError(cb, "Couldn’t save the booking checkpoint. Please try again.");
      return;
    }
    stage = Stage.SUBMITTING;
    ticket = "";
    boolean sent = s.commit().tap();
    if (!sent) {
      finishError(cb, "Uber didn’t confirm receipt of the tap. Check the ride in Uber.");
      return;
    }
    String firstButton = s.commit().label;
    boolean[] continued = {false};
    await(
        16000,
        () -> {
          var now = screen();
          if (now == null) return false;
          if (!continued[0]
              && firstButton.toLowerCase(Locale.ROOT).startsWith("choose ")
              && now.pickupReview(pickup, chosen, duplicateName, product, fare)) {
            continued[0] =
                true; // Only this distinct step for the same reviewed quote, never replay the first
            // click.
            now.commit().tap();
            return false;
          }
          if (now.trip().isBlank()) return false;
          report(now.trip(), cb);
          return true;
        },
        () ->
            finishError(
                cb,
                "Uber hasn’t shown a request result. Check its screen before taking another"
                    + " action."));
  }

  void report(String result, Reply cb) {
    stage = Stage.REQUESTED;
    message(
        result.equals("driver_assigned")
            ? "Uber shows a driver assigned."
            : "Uber is looking for a driver.");
    cb.send(json("ok", true, "state", result));
  }

  void status(Reply cb) {
    var s = screen();
    if (s != null && !s.trip().isEmpty()) {
      report(s.trip(), cb);
      return;
    }
    cb.send(
        json("state", stage.name(), "message", prefs.getString("message", "Ready for a ride.")));
  }
}
