package in.sanghi.ride;

import android.app.Activity;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.widget.LinearLayout;
import android.widget.Space;
import android.widget.TextView;

/** Shared paper, ink and lettering for Sangi’s native companion screens. */
abstract class CompanionActivity extends Activity {
  static final int INK = 0xff1e3251, PAPER = 0xfffff9ef, MUTED = 0xff4c5661, RULE = 0xffccad8a, APRICOT = 0xfffde2c2;
  Typeface serif;

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    serif = Typeface.createFromAsset(getAssets(), "type/InstrumentSerif-Regular.ttf");
  }

  int dp(float n) {
    return Math.round(n * getResources().getDisplayMetrics().density);
  }

  GradientDrawable box(int color, int radius, int outline) {
    var d = new GradientDrawable();
    d.setColor(color);
    d.setCornerRadius(dp(radius));
    if (outline != 0) d.setStroke(dp(1), outline);
    return d;
  }

  TextView label(String text, int size, int color) {
    TextView t = new TextView(this);
    t.setText(text);
    t.setTextSize(size);
    t.setTextColor(color);
    t.setIncludeFontPadding(false);
    return t;
  }

  void gap(LinearLayout l, int n) {
    l.addView(new Space(this), 1, dp(n));
  }

  LinearLayout column() {
    var l = new LinearLayout(this);
    l.setOrientation(LinearLayout.VERTICAL);
    return l;
  }

  GradientDrawable sheet(int radius) {
    GradientDrawable background = box(PAPER, 0, 0);
    int r = dp(radius);
    background.setCornerRadii(new float[] {r,r,r,r,0,0,0,0});
    return background;
  }
}
