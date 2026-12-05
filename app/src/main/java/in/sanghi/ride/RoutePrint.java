package in.sanghi.ride;

import android.content.Context;
import android.graphics.*;
import android.view.View;

/** A small, two-colour street print for the ride ticket. Coordinates are illustration space. */
final class RoutePrint extends View {
  private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

  RoutePrint(Context c) {
    super(c);
    setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
  }

  private void stroke(Canvas c, Path path, int color, float width) {
    p.setStyle(Paint.Style.STROKE);
    p.setStrokeWidth(width);
    p.setStrokeCap(Paint.Cap.ROUND);
    p.setStrokeJoin(Paint.Join.ROUND);
    p.setColor(color);
    c.drawPath(path, p);
  }

  protected void onDraw(Canvas c) {
    super.onDraw(c);
    c.save();
    c.scale(getWidth() / 360f, getHeight() / 147f);
    c.drawColor(0xffeae2cf);
    c.save();
    c.rotate(-23, 180, 74);
    for (int i = -220; i < 540; i += 32)
      for (int j = -130; j < 320; j += 28) {
        p.setStyle(Paint.Style.FILL);
        p.setColor(((i + j) % 3 == 0) ? 0xffd7d9c3 : 0xffddd3bd);
        c.drawRoundRect(i, j, i + 26, j + 22, 3, 3, p);
      }
    c.restore();
    Path river = new Path();
    river.moveTo(202, -20);
    river.cubicTo(299, 22, 122, 59, 218, 104);
    river.quadTo(278, 138, 226, 168);
    stroke(c, river, 0xffb3c4c6, 23);
    Path road = new Path();
    road.moveTo(-8, 131);
    road.cubicTo(87, 110, 94, 70, 173, 67);
    road.cubicTo(233, 63, 222, 28, 375, 18);
    stroke(c, road, 0xfff9f3e2, 13);
    Path route = new Path();
    route.moveTo(49, 107);
    route.lineTo(108, 82);
    route.quadTo(124, 74, 139, 73);
    route.lineTo(192, 67);
    route.quadTo(205, 65, 214, 55);
    route.lineTo(239, 35);
    route.lineTo(287, 35);
    stroke(c, route, 0xfffaf4e8, 8);
    stroke(c, route, Home.INK, 3.6f);
    p.setStyle(Paint.Style.FILL);
    p.setColor(Home.INK);
    c.drawCircle(49, 107, 7, p);
    p.setColor(Home.PAPER);
    c.drawCircle(49, 107, 3, p);
    Path pin = new Path();
    pin.moveTo(287, 35);
    pin.cubicTo(283, 30, 275, 23, 277, 17);
    pin.cubicTo(279, 7, 295, 7, 297, 17);
    pin.cubicTo(299, 23, 291, 31, 287, 35);
    pin.close();
    p.setColor(0xff945137);
    c.drawPath(pin, p);
    p.setColor(Home.PAPER);
    c.drawCircle(287, 19, 3.3f, p);
    c.save();
    c.rotate(-10, 170, 70);
    p.setColor(Home.INK);
    c.drawRoundRect(154, 61, 185, 78, 5, 5, p);
    p.setColor(0xffebc36d);
    c.drawRoundRect(156, 63, 183, 76, 4, 4, p);
    p.setColor(Home.INK);
    c.drawRoundRect(162, 64, 177, 75, 2, 2, p);
    p.setColor(0xffdfb461);
    c.drawRect(166, 64, 174, 75, p);
    c.restore();
    c.restore();
  }
}
