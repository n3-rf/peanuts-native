package dev.nxnative.android;

/**
 * Game settings › Aspect ratio › Screen shape: the picture takes the shape of the game window, so it fills the whole screen instead of a fixed ratio. The launcher passes
 * DM_VK_PICTURE_ASPECT=<w>:<h> of the window the game will have (the same switch the fixed shapes use: the present fits the game's 16:9 frame into that shape, the game's
 * cameras and 2D layer follow it). The window's width and height are reduced by their greatest common divisor, so the fit is exact (no bars, no crop). Read once at the
 * start: a fold or a turn afterwards leaves the picture at the old shape (fitted, with bars) until the next start. Pure Java: checked on the JVM (ScreenShapeJvmTest).
 */
final class ScreenShape {
    private ScreenShape() {}

    /** The stored Aspect ratio choice that means "the window's own shape" (Prefs.aspect) */
    static final String CHOICE = "screen";

    // Within this share of 16:9 the game's own picture is already the screen's shape: nothing is passed, the game and every code path stay as shipped
    static final double NEAR_169 = 0.04;
    // The host's cameras (oot_wide.c) follow shapes from 0.4 to 4.0 only, and a portrait phone's 9:20 (0.45) gives a Vert+ camera that shows mostly sky (cover screen,
    // 2026-11-13): the narrow end is clamped to 4:5 (bars above and below the picture on a taller window), the wide end to 3.99
    static final double MIN = 0.8, MAX = 3.99;

    /**
     * The "w:h" for a window of widthPx x heightPx, or null when it is within NEAR_169 of 16:9 (or unknown). landscapeLocked: the window will be turned to landscape
     * (a phone with the Landscape rotation setting), whichever way the display is reported at this moment.
     */
    static String ratio(int widthPx, int heightPx, boolean landscapeLocked) {
        if (widthPx <= 0 || heightPx <= 0) return null;
        int w = widthPx, h = heightPx;
        if (landscapeLocked && w < h) { w = heightPx; h = widthPx; }
        double a = (double) w / h;
        if (Math.abs(a / (16.0 / 9.0) - 1) < NEAR_169) return null;
        if (a < MIN) return "4:5";
        if (a > MAX) return "399:100";
        int g = gcd(w, h);
        return (w / g) + ":" + (h / g);
    }

    private static int gcd(int a, int b) { return b == 0 ? a : gcd(b, a % b); }

    // PEANUTS(personal build fold13y): screen render (DM_SCREEN_RENDER=1, Display › Fill, screen-shaped image). The game renders into an image of the screen's shape
    // within the pixels of a 1280x720 frame, its sides multiples of 8; the host picks it (aspect_plan.h asp_render_size) and this is its copy, for the touch mapping
    // (the picture is shown at the image's own shape: vka_present.c, PictureFit.near)
    static final long RENDER_BUDGET = 1280L * 720;
    static final int RENDER_ALIGN = 8;

    /** {w, h} of the image for a shape (width / height) within budget pixels, each a multiple of align; null for no shape */
    static int[] renderSize(double shape, long budget, int align) {
        if (!(shape > 0) || align <= 0 || budget < (long) align * align) return null;
        long bw = 0, bh = 0;
        // asp_render_size's loop as is: widths in steps of align, h = round(w / shape / align) * align, the largest pair within the budget, ties to the nearest shape
        for (long x = align; x * align <= budget; x += align) {
            long y = Math.round(x / shape / align) * align;
            if (y < align || x * y > budget) continue;
            if (x * y > bw * bh || (x * y == bw * bh && Math.abs((double) x / y - shape) < Math.abs((double) bw / bh - shape))) { bw = x; bh = y; }
        }
        return bw == 0 ? null : new int[] {(int) bw, (int) bh};
    }

    // asp_screen_render's "%d:%d" read with nothing after it (sscanf skips blanks and takes a sign before each number)
    private static final java.util.regex.Pattern ASPECT = java.util.regex.Pattern.compile("\\s*[+-]?\\d+:\\s*[+-]?\\d+");

    /**
     * The host's decision (aspect_plan.h asp_screen_render) from a start's final lines, the last of each key: DM_SCREEN_RENDER exactly "1", DM_VK_PICTURE_ASPECT
     * "w:h" with a shape within 0.4..4, no "hud_fill/" in DM_ROMFS_OVERLAY, and screen_reg rows for the pack's main build in DM_ASPECT_PLAN (screenReg). {w, h} of
     * the image, or null: the mode is off
     */
    static int[] screenRender(String sw, String aspect, String overlay, boolean screenReg) {
        if (!"1".equals(sw) || aspect == null || !screenReg || !ASPECT.matcher(aspect).matches()) return null;
        if (overlay != null && overlay.contains("hud_fill/")) return null;
        String[] c = aspect.split(":");
        int aw, ah;
        try { aw = Integer.parseInt(c[0].trim()); ah = Integer.parseInt(c[1].trim()); } catch (NumberFormatException e) { return null; }
        if (aw <= 0 || ah <= 0) return null;
        double shape = (double) aw / ah;
        if (!(shape > 0.4 && shape < 4.0)) return null;
        return renderSize(shape, RENDER_BUDGET, RENDER_ALIGN);
    }

    /** The same for a "w:h" (ratio's), at the host's budget and alignment; null for none */
    static int[] renderSize(String ratio) {
        if (ratio == null) return null;
        String[] c = ratio.split(":");
        try {
            int w = Integer.parseInt(c[0].trim()), h = c.length == 2 ? Integer.parseInt(c[1].trim()) : 0;
            return w > 0 && h > 0 ? renderSize((double) w / h, RENDER_BUDGET, RENDER_ALIGN) : null;
        } catch (NumberFormatException e) { return null; }
    }
}
