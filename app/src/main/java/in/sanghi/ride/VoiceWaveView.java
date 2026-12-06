package in.sanghi.ride;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

/** The dial's brass index marks extend and change colour with the voice being heard. */
public final class VoiceWaveView extends View {
  private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final float[] levels = new float[VoiceSpectrum.BANDS];
  private static final int TICKS = 64;

  public VoiceWaveView(Context context) {
    this(context, null);
  }

  public VoiceWaveView(Context context, android.util.AttributeSet attrs) {
    super(context, attrs);
    setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    paint.setStrokeCap(Paint.Cap.ROUND);
  }

  @Override protected void onDraw(Canvas canvas) {
    Voice voice = Voice.active;
    long now = SystemClock.elapsedRealtime();
    long mic = voice == null ? 0 : voice.micSpectrum.read(now);
    long output = voice == null ? 0 : voice.outputSpectrum.read(now);
    for (int i = 0; i < levels.length; i++) {
      float value = Math.max((mic >>> (5 * i)) & 31, (output >>> (5 * i)) & 31) / 31f;
      levels[i] += (value - levels[i]) * (value > levels[i] ? .65f : .19f);
    }
    canvas.save();
    canvas.translate(getWidth() / 2f, getHeight() / 2f);
    float scale = Math.min(getWidth(), getHeight()) / 160f;
    canvas.scale(scale, scale);
    for (int i = 0; i < TICKS; i++) {
      // Mirrored frequency scale around the radio dial, bass at six o'clock.
      float band = Math.abs(i - TICKS / 2) * (levels.length - 1f) / (TICKS / 2);
      int low = (int) band;
      float energy = levels[low] + (levels[Math.min(low + 1, levels.length - 1)] - levels[low]) * (band - low);
      paint.setColor(android.graphics.Color.rgb((int) (191 - 133 * energy),
          (int) (147 - 64 * energy), (int) (82 + 72 * energy)));
      paint.setStrokeWidth(1.5f + energy);
      canvas.drawLine(0, -59, 0, -61.5f - 14 * energy, paint);
      canvas.rotate(360f / TICKS);
    }
    canvas.restore();
    if (voice != null && isShown() && getWindowVisibility() == VISIBLE) postInvalidateDelayed(32);
  }
}
