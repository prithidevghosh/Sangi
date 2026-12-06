package in.sanghi.fixture;

import android.app.Activity;
import android.content.*;
import android.os.*;
import android.text.*;
import android.view.View;
import android.widget.*;

/**
 * Deliberately separate Android app for testing accessibility against real views without
 * dispatching rides.
 */
public final class Fixture extends Activity {
  LinearLayout page, results;
  String query = "", chosen = "", product = "Uber Go", state = "home";
  int price = 184;
  boolean acBooking, bikeBooking, xlBooking, duplicateHeader, hideFareRoute;
  boolean compareFares, loadingFares, needsBranch, dropAlreadySet, staleAirport;
  boolean refinedPickup;
  String pinStreet = "Lake Road";
  String pickup = "Lake Road Gate 2";
  boolean multi, missingPickup, unknownResult, replaceOptions, submitted;
  final Handler ui = new Handler(Looper.getMainLooper());
  final BroadcastReceiver controls =
      new BroadcastReceiver() {
        public void onReceive(Context c, Intent i) {
          if (i.getBooleanExtra("faresReady", false)) {
            loadingFares = false;
            if (state.equals("quote")) quote();
          }
          if (i.hasExtra("movePin") && state.equals("pickup")) {
            pinStreet = "Park Road";
            finalPickup();
          }
          if (i.hasExtra("price")) {
            price = i.getIntExtra("price", 184);
            if (state.equals("quote")) quote();
          }
          if (i.hasExtra("replace")) {
            replaceOptions = true;
            if (state.equals("search")) suggest();
          }
        }
      };

  public void onCreate(Bundle b) {
    super.onCreate(b);
    var flags = getSharedPreferences("scenario", 0);
    if (getIntent().hasExtra("multi"))
      flags
          .edit()
          .putBoolean("multi", getIntent().getBooleanExtra("multi", false))
          .putBoolean("missingPickup", getIntent().getBooleanExtra("missingPickup", false))
          .putBoolean("unknown", getIntent().getBooleanExtra("unknown", false))
          .commit();
    staleAirport = flags.getBoolean("staleAirport", false);
    dropAlreadySet = flags.getBoolean("dropAlreadySet", false);
    needsBranch = flags.getBoolean("needsBranch", false);
    loadingFares = flags.getBoolean("loadingFares", false);
    compareFares = flags.getBoolean("compareFares", false);
    if (compareFares) product = "Auto";
    xlBooking = flags.getBoolean("xlBooking", false);
    bikeBooking = flags.getBoolean("bikeBooking", false);
    acBooking = flags.getBoolean("acBooking", false);
    duplicateHeader = flags.getBoolean("duplicateHeader", false);
    hideFareRoute = flags.getBoolean("hideFareRoute", false);
    if (acBooking) product = "Non AC Saver";
    refinedPickup = flags.getBoolean("refinedPickup", false);
    multi = flags.getBoolean("multi", false);
    missingPickup = flags.getBoolean("missingPickup", false);
    unknownResult = flags.getBoolean("unknown", false);
    var f = new IntentFilter("in.sanghi.fixture.CHANGE");
    if (Build.VERSION.SDK_INT >= 33) registerReceiver(controls, f, Context.RECEIVER_EXPORTED);
    else registerReceiver(controls, f);
    base();
    text("Ride test fixture");
    if (flags.getBoolean("nestedHome", false)) {
      var outer = new FrameLayout(this);
      outer.setOnClickListener(v -> {}); // Container consumes a click without opening the planner.
      var inner = new FrameLayout(this);
      int[] attempts = {0};
      inner.setOnClickListener(v -> { if (++attempts[0] == 2) search(); });
      var label = new TextView(this);
      label.setContentDescription("Where to?");
      inner.addView(label, -1, 120);
      outer.addView(inner, -1, 120);
      page.addView(outer, -1, 150);
    } else button("Where to?", v -> search());
  }

  protected void onDestroy() {
    unregisterReceiver(controls);
    super.onDestroy();
  }

  void base() {
    page = new LinearLayout(this);
    page.setOrientation(1);
    page.setPadding(32, 64, 32, 32);
    setContentView(page);
  }

  TextView text(String v) {
    var t = new TextView(this);
    t.setText(v);
    t.setTextSize(20);
    page.addView(t);
    return t;
  }

  Button button(String name, View.OnClickListener click) {
    var b = new Button(this);
    b.setAllCaps(false);
    b.setText(name);
    b.setOnClickListener(click);
    page.addView(b);
    return b;
  }

  void search() {
    base();
    state = "search";
    button("Pickup: " + pickup, v -> editPickup()).setId(R.id.ub__location_edit_search_pickup_view);
    text("Enter destination");
    var input = new EditText(this);
    input.setSingleLine(true);
    input.setHint("Where to?");
    page.addView(input);
    results = new LinearLayout(this);
    results.setId(R.id.search_results);
    results.setOrientation(1);
    page.addView(results);
    input.addTextChangedListener(
        new TextWatcher() {
          public void beforeTextChanged(CharSequence s, int a, int c, int f) {}

          public void afterTextChanged(Editable e) {}

          public void onTextChanged(CharSequence s, int a, int b, int c) {
            query = s.toString();
            ui.removeCallbacksAndMessages(null);
            ui.postDelayed(() -> suggest(), 350);
          }
        });
    if (staleAirport && !chosen.isBlank()) input.setText(chosen.split(" · ", 2)[0]);
  }

  @Override public void onBackPressed() {
    if (staleAirport && state.equals("quote")) search();
    else super.onBackPressed();
  }

  void editPickup() {
    base();
    var field = new EditText(this);
    field.setId(R.id.ub__location_edit_search_pickup_edit);
    field.setSingleLine(true);
    page.addView(field);
    var list = new LinearLayout(this);
    list.setId(R.id.ub__text_search_v2_results);
    page.addView(list);
    field.addTextChangedListener(new TextWatcher() {
      public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
      public void afterTextChanged(Editable s) {}
      public void onTextChanged(CharSequence s, int start, int before, int count) {
        list.removeAllViews();
        String query = s.toString();
        if (query.isBlank()) return;
        String name = query.equals("12.97160, 77.59460") ? "Lake Road Gate" : query;
        var row = new LinearLayout(Fixture.this);
        row.setContentDescription(name + ", Bengaluru");
        var title = new TextView(Fixture.this);
        title.setText(name);
        row.addView(title);
        row.setOnClickListener(v -> {
          pickup = name;
          if (dropAlreadySet) {
            chosen = staleAirport ? "Previous Workspace" : "Blue Peacock Library · Central branch";
            quote();
          } else search();
        });
        list.addView(row);
      }
    });
  }

  void suggest() {
    results.removeAllViews();
    if (query.isBlank() || (needsBranch && !query.contains("Branch"))) return;
    boolean airport = staleAirport && query.contains("Airport");
    String[] branches = airport ? new String[]{"Terminal 1", "Terminal 2"} : new String[]{"North Gate", "South Gate"};
    for (String branch : branches) {
      if (airport && query.contains("Terminal 1") && !branch.equals("Terminal 1")) continue;
      String title = airport ? "Kempegowda International Airport" : query;
      if (acBooking && !duplicateHeader) title += " " + branch;
      String label = title + " · " + (replaceOptions ? "Revised " : "") + branch + ", Bengaluru";
      Button row = new Button(this);
      row.setId(View.generateViewId());
      row.setAllCaps(false);
      row.setText(label);
      results.addView(row);
      row.setOnClickListener(
          v -> {
            chosen = label;
            quote();
          });
    }
  }

  void route() {
    if (!missingPickup) text("Pickup: " + pickup);
    text("Destination: " + chosen);
  }

  void fareList() {
    var scroll = new ScrollView(this);
    scroll.setId(R.id.order_selection_order_list);
    page.addView(scroll, -1, 230);
    var list = new LinearLayout(this);
    list.setOrientation(1);
    scroll.addView(list);
    String[] products = {"Auto", "Uber Go", "Premier", "Uber Moto", "Go Sedan"};
    int[] fares = {125, 210, 310, 74, 280};
    for (int i = 0; i < products.length; i++) {
      String name = products[i];
      var row = new Button(this);
      row.setAllCaps(false);
      row.setText(name + (i == 3 ? " · 2–5 min" : "") + " · ₹" + fares[i]);
      if (i == 0) row.setContentDescription("Auto,Fare ₹125,4 minutes");
      row.setSelected(name.equals(product));
      row.setOnClickListener(v -> { product = name; quote(); });
      list.addView(row, -1, 180);
    }
  }

  void quote() {
    state = "quote";
    base();
    if (acBooking) {
      text("Choose a ride");
      button(hideFareRoute ? "Review trip" : pickup + " to " + chosen.split(" · ")[0], v -> search());
      var list = new LinearLayout(this);
      list.setOrientation(1);
      list.setId(R.id.order_selection_order_list);
      page.addView(list);
      String requested = bikeBooking ? "Bike Saver" : "Uber Go AC";
      String requestedFare = bikeBooking ? "₹136.73" : "₹184";
      if (xlBooking) {
        requested = "UberXL";
        requestedFare = "₹563.12";
      }
      String saverFare = getSharedPreferences("scenario", 0).getBoolean("legacyWarningRide", false) ? "₹216.68" : "₹170";
      for (String name : new String[]{requested, "Non AC Saver"}) {
        var row = new Button(this);
        String cost = name.equals(requested) ? requestedFare : saverFare;
        row.setContentDescription((name.equals(product) ? "Selected, " : "") + name + ", Fare " + cost + ", 3 minutes");
        row.setOnClickListener(v -> { product = name; quote(); });
        list.addView(row);
      }
      button("Choose " + product, v -> { if (refinedPickup) finalPickup(); else submit(); });
      return;
    }
    route();
    if (staleAirport && chosen.equals("Previous Workspace")) {
      text("Choose a ride");
      button(pickup + " to " + chosen, v -> search());
    }
    if (loadingFares) { text("Finding rides"); return; }
    if (compareFares) fareList();
    else for (String p : new String[] {"Uber Go", "Uber Auto"}) {
      var b =
          button(
              p + " · ₹" + (p.equals("Uber Go") ? price : price - 40),
              v -> {
                product = p;
                quote();
              });
      b.setSelected(p.equals(product));
    }
    button(
        "Choose " + product,
        v -> {
          if (refinedPickup) finalPickup();
          else if (multi) {
            state = "pickup";
            base();
            route();
            text(product + " · ₹" + price);
            button("Confirm pickup", w -> submit());
          } else submit();
        });
  }

  void finalPickup() {
    state = "pickup";
    base();
    text("Pick-up on " + pinStreet).setId(R.id.address_text);
    text("Confirm the pickup spot").setId(R.id.header_view__label_text_view);
    text(pickup).setId(R.id.header_view__paragraph_text_view);
    var section = new LinearLayout(this);
    section.setId(R.id.ub__location_refinement_sheet_selection_section_list_item_view);
    var title = new TextView(this);
    title.setText(pickup);
    title.setId(R.id.title_text);
    section.addView(title);
    page.addView(section);
    button("Confirm pickup", v -> submit()).setId(R.id.confirm_button);
  }

  void submit() {
    submitted = true;
    getPreferences(0)
        .edit()
        .putInt("requests", getPreferences(0).getInt("requests", 0) + 1)
        .commit();
    state = "submitted";
    base();
    text(unknownResult ? "Please wait" : "Looking for a driver");
    if (!unknownResult)
      ui.postDelayed(
          () -> {
            base();
            text("Your driver is on the way");
            text("Driver: Asha");
            text("Vehicle: White Swift Dzire");
            text("KA 01 AB 2345");
            text("Arriving in 4 minutes");
            text("Ride PIN: 9876");
          },
          2500);
  }
}
