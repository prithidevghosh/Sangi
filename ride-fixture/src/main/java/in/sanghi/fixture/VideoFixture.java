package in.sanghi.fixture;

import android.app.Activity;
import android.app.SearchManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Stand-in YouTube window with a sponsored row, playable titles and independently advancing time. */
public final class VideoFixture extends Activity {
  final Handler main = new Handler(Looper.getMainLooper());
  LinearLayout page;
  String query;
  int index, seconds;
  boolean paused, silent;
  TextView position;

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    query = getIntent().getStringExtra(SearchManager.QUERY);
    if (query == null && getIntent().getData() != null) query = getIntent().getData().getQueryParameter("search_query");
    if (query == null) { finish(); return; }
    silent = query.equals("quiet fixture");
    reset();
    text(R.id.video_search_query, query);
    button(R.id.video_title, "Sponsored · Buy something", () -> { throw new AssertionError("Tapped an ad"); });
    if (getIntent().getBooleanExtra("reverseResults", false)) {
      button(R.id.video_title, query + " – second performance", () -> open(1));
      button(R.id.video_title, query + " – first performance", () -> open(0));
    } else {
      button(R.id.video_title, query + " – first performance", () -> open(0));
      button(R.id.video_title, query + " – second performance", () -> open(1));
    }
  }
  void reset() {
    main.removeCallbacksAndMessages(null);
    page = new LinearLayout(this);
    page.setOrientation(LinearLayout.VERTICAL);
    setContentView(page);
  }
  TextView text(int id, String value) {
    var view = new TextView(this); view.setId(id); view.setText(value); page.addView(view);
    return view;
  }
  void button(int id, String value, Runnable action) {
    var button = new Button(this); button.setId(id); button.setAllCaps(false); button.setText(value);
    button.setOnClickListener(v -> action.run()); page.addView(button);
  }
  void open(int item) { index = item; seconds = 0; paused = false; player(); }
  void player() {
    reset();
    text(R.id.player_video_title, query + (index == 0 ? " – first performance" : " – second performance"));
    position = text(R.id.player_current_time, "0:" + (seconds < 10 ? "0" : "") + seconds);
    button(R.id.player_play_pause, paused ? "Play" : "Pause", () -> { paused = !paused; player(); });
    button(R.id.player_next_button, "Next video", () -> open(1));
    button(R.id.player_previous_button, "Previous video", () -> open(0));
    if (!paused && !silent) tick();
  }
  void tick() {
    main.postDelayed(() -> { seconds++; position.setText("0:" + (seconds < 10 ? "0" : "") + seconds); tick(); }, 1000);
  }
  @Override public void onDestroy() { main.removeCallbacksAndMessages(null); super.onDestroy(); }
}
