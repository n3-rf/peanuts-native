package dev.nxnative.android;

/** ScreenShape (the window's own picture shape) and GameOrientation's rotation setting; prints "ok" */
public final class ScreenShapeJvmTest {
    static void check(boolean c, String what) { if (!c) { System.err.println("FAIL: " + what); System.exit(1); } }
    static void eq(String got, String want, String what) { check(want == null ? got == null : want.equals(got), what + ": " + got + " (wanted " + want + ")"); }

    public static void main(String[] a) {
        // A 19.5:9 phone (2400x1104 window, 1080x2448 display) and an exact 20:9
        eq(ScreenShape.ratio(2448, 1080, true), "34:15", "Honor-style 2448x1080");
        eq(ScreenShape.ratio(2400, 1080, true), "20:9", "20:9 reduced");
        eq(ScreenShape.ratio(1080, 2400, true), "20:9", "reported upright, locked to landscape: turned");
        eq(ScreenShape.ratio(1080, 2400, false), "4:5", "automatic rotation, upright 9:20: clamped to 4:5");
        // The foldable's inner screen, either way
        eq(ScreenShape.ratio(2352, 2172, false), "196:181", "inner screen landscape");
        eq(ScreenShape.ratio(2172, 2352, false), "181:196", "inner screen portrait");
        // A 16:9 (or within 4 %) window passes nothing
        eq(ScreenShape.ratio(1920, 1080, true), null, "16:9");
        eq(ScreenShape.ratio(2560, 1440, false), null, "16:9 bigger");
        eq(ScreenShape.ratio(1280, 720, true), null, "720p");
        eq(ScreenShape.ratio(1920, 1040, true), null, "1.85:1 is within 4 % of 16:9");
        eq(ScreenShape.ratio(2160, 1080, true), "2:1", "2:1 is 12 % wider");
        // The very wide 2.17:1 (2340x1080) stays inside the host's range and exact
        eq(ScreenShape.ratio(2340, 1080, true), "13:6", "2.17:1");
        // Out of the host's range: clamped
        eq(ScreenShape.ratio(5000, 1000, true), "399:100", "5:1 clamped");
        eq(ScreenShape.ratio(1000, 5000, false), "4:5", "1:5 clamped to 4:5");
        // Unknown
        eq(ScreenShape.ratio(0, 1080, true), null, "no width");
        eq(ScreenShape.ratio(1080, -1, false), null, "no height");
        // A coprime size is passed as it is
        eq(ScreenShape.ratio(2411, 1080, true), "2411:1080", "coprime");
        // PEANUTS(personal build fold13y): screen render's image (aspect_plan.h asp_render_size): the screen's shape within 1280x720 pixels, sides multiples of 8
        int[] r = ScreenShape.renderSize(2184.0 / 1968, ScreenShape.RENDER_BUDGET, ScreenShape.RENDER_ALIGN);
        check(r[0] == 1008 && r[1] == 912, "inner screen 2184x1968: " + r[0] + "x" + r[1]);
        r = ScreenShape.renderSize(0.8, ScreenShape.RENDER_BUDGET, ScreenShape.RENDER_ALIGN);
        check(r[0] == 856 && r[1] == 1072, "4:5: " + r[0] + "x" + r[1]);
        r = ScreenShape.renderSize(16.0 / 9, ScreenShape.RENDER_BUDGET, ScreenShape.RENDER_ALIGN);
        check(r[0] == 1280 && r[1] == 720, "16:9: " + r[0] + "x" + r[1]);
        r = ScreenShape.renderSize("273:246");   // 2184:1968 reduced
        check(r[0] == 1008 && r[1] == 912, "from the ratio: " + r[0] + "x" + r[1]);
        // The C loop's own results (asp_render_size compiled from dm/host/aspect_plan.h): same width scan, same rounding, same tie break
        int[][] c = {{2, 1, 1352, 680}, {20, 9, 1424, 640}, {16, 10, 1208, 752}, {3, 2, 1168, 776}, {4, 3, 1104, 832}, {21, 9, 1464, 624}};
        for (int[] k : c) {
            int[] q = ScreenShape.renderSize(k[0] + ":" + k[1]);
            check(q[0] == k[2] && q[1] == k[3], k[0] + ":" + k[1] + " as the C: " + q[0] + "x" + q[1] + " (wanted " + k[2] + "x" + k[3] + ")");
        }
        // The host's decision on the start's final lines (asp_screen_render), screen_reg rows for the build given
        int[] d = ScreenShape.screenRender("1", "2:1", null, true);
        check(d != null && d[0] == 1352 && d[1] == 680, "on: 2:1");
        d = ScreenShape.screenRender("1", "16:9", "", true);
        check(d != null && d[0] == 1280 && d[1] == 720, "16:9 is a shape too");
        check(ScreenShape.screenRender("1", "2:1", null, false) == null, "no screen_reg rows: off");
        check(ScreenShape.screenRender("0", "2:1", null, true) == null && ScreenShape.screenRender(null, "2:1", null, true) == null && ScreenShape.screenRender(" 1", "2:1", null, true) == null, "not exactly 1: off");
        check(ScreenShape.screenRender("1", null, null, true) == null, "no shape: off");
        check(ScreenShape.screenRender("1", "2:1 ", null, true) == null && ScreenShape.screenRender("1", "2:1x", null, true) == null && ScreenShape.screenRender("1", "2.0:1", null, true) == null
                && ScreenShape.screenRender("1", "2", null, true) == null, "not strictly w:h: off");
        check(ScreenShape.screenRender("1", " 2: 1", null, true) != null, "sscanf's blanks before a number");
        check(ScreenShape.screenRender("1", "0:1", null, true) == null && ScreenShape.screenRender("1", "-2:1", null, true) == null, "not positive: off");
        check(ScreenShape.screenRender("1", "2:5", null, true) == null && ScreenShape.screenRender("1", "4:1", null, true) == null && ScreenShape.screenRender("1", "399:100", null, true) != null, "0.4..4 only");
        check(ScreenShape.screenRender("1", "2:1", "/a/mods/x:/a/hud_fill/2_1", true) == null && ScreenShape.screenRender("1", "2:1", "/a/mods/x", true) != null, "a hud_fill overlay: off");
        for (double s : new double[] {0.8, 0.9, 1.0, 1.1098, 1.5, 2.0, 2.1667, 2.4, 3.99}) {
            int[] q = ScreenShape.renderSize(s, ScreenShape.RENDER_BUDGET, ScreenShape.RENDER_ALIGN);
            check((long) q[0] * q[1] <= ScreenShape.RENDER_BUDGET && q[0] % 8 == 0 && q[1] % 8 == 0, "within the budget, multiples of 8: " + s);
            check(Math.abs((double) q[0] / q[1] / s - 1) < 0.02, "the shape kept: " + s + " -> " + q[0] + "x" + q[1]);
        }
        check(ScreenShape.renderSize(0, ScreenShape.RENDER_BUDGET, 8) == null && ScreenShape.renderSize(null) == null && ScreenShape.renderSize("x:1") == null, "no shape");
        // The rotation setting: Automatic never fixes the orientation, Landscape is the old rule
        check(!GameOrientation.fixedLandscape(1080, 2448, 2.8f, true), "automatic on a phone: no request");
        check(!GameOrientation.fixedLandscape(1600, 2560, 2.0f, true), "automatic on a tablet: no request");
        check(GameOrientation.fixedLandscape(1080, 2448, 2.8f, false), "landscape setting on a phone: sensorLandscape");
        check(!GameOrientation.fixedLandscape(2172, 2352, 3.0f, false), "landscape setting on the inner screen: still none");
        check(GameOrientation.fixedLandscape(0, 0, 0f, true) == false, "automatic: unknown size is still no request");
        System.out.println("ok");
    }
}
