package dev.peanuts;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;
import android.text.Layout;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.RelativeSizeSpan;
import android.util.Log;
import android.view.DisplayCutout;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

import dev.peanuts.companion.CompanionPage;
import dev.peanuts.screens.Screens;
import dev.peanuts.settings.CompanionSection;

/**
 * Peanuts Native: the companion and the overlay's stats in the free space of the game's own screen, for a foldable's inner screen or any screen where the game's
 * picture leaves a large band (the window outside the picture, as Display › Picture places and sizes it). Nothing here knows a device: everything follows from the
 * window's size, the picture's rectangle, the display cutout, the on-screen controls and the screen's density, again at every change (a turn, a half turn, a fold,
 * the picture's size or position, the controls shown or hidden).
 *
 * <p>Off unless the game's Companion screen is This screen (CompanionSection.FREE): chosen on the game's page, or every game's default with Settings › Screens ›
 * Companion screen on This screen (PeanutsPrefs.companionScreen, Second screen by default), on a large screen (CompanionSection.largeScreen). Decided once, at the game's start
 * ({@link #on}), as the companion's loading is. Then:
 * <ul>
 * <li>The free band is the largest part of the window outside the picture, less the display cutout, less the on-screen controls while they show: the largest
 *     rectangle of the band that none of them overlaps ({@link #clear}), so neither the companion nor the stats cover a button or take its touches.</li>
 * <li>A band whose short side is at least {@link #MIN_DP} dp takes the companion at its page's shape, its full height, at the place the in-game panel says (Auto /
 *     Centre / Left / Right / Hidden, per game, live: {@link #rows}). The stats fill the rest of the band. Centre: the stats' lines are cut in two, in their order,
 *     where the two heights are the most equal, one part on each side. Left / Right: one zone, the rest of the band. Auto: Centre, unless Right gives a text more
 *     than {@link #AUTO_RIGHT} times larger.</li>
 * <li>The companion gets smaller while the stats would be under {@link #SHRINK_UNTIL} times their size of today (never under {@link #MIN_DP} dp); under 1 time the
 *     companion is alone in the band.</li>
 * <li>Companion hidden, or none loaded: the stats fill the whole band. A band under {@link #MIN_DP} dp gets the stats alone only when the picture sits at the top or the
 *     bottom (one band, not two) and their text is at least {@link #ALONE_MIN} times today's; else nothing changes. With no companion in the plan the runtime is
 *     told the page is not shown (Bridge.present), so it skips its sampling and its page.</li>
 * </ul>
 *
 * <p>Both are drawn into the game's own images by the host's present, as the overlay is (issue #34: a view over the game's SurfaceView that changes makes the window
 * draw again on the GPU and gives the compositor a second moving layer). The companion's page: Bridge.pageRect, vka_present.c pg_draw, which sends up only the rows
 * the runtime changed; the view here (CompanionPage, window null) is clear and never drawn, it only takes the touches. The stats: Overlay.Block's TextView as today,
 * only larger and without their pill; the layout reads the line bounds of that TextView's Layout and nothing else, so a line the developer adds, removes or reorders
 * is laid out the same way. In each zone the lines go into 1 to 3 columns (up to 6 for the stats alone), whichever gives the largest text, all at one size, the room
 * left spread between the lines, on a plain background that fills the zone. The host draws the block in bands, each line where it goes (Bridge.overlayBands,
 * engine/peanuts/peanuts_graph.c), and sends up only the frame-time bars at each game frame. The stats' own switches stay as they are: the overlay's master switch and
 * one per item.
 */
public final class FreeSpace {
    private FreeSpace() {}

    static final String TAG = "peanuts";
    /** The companion's place for one game: the in-game panel's own settings file and key form (upstream's Prefs.of, Prefs.gameKey: "launcher", key@title ID) */
    static final String PREFS_GAME = "launcher", KEY_PLACE = "free_space_place";
    public static final String AUTO = "auto", CENTRE = "centre", LEFT = "left", RIGHT = "right", HIDDEN = "hidden";
    public static final String[] PLACES = {AUTO, CENTRE, LEFT, RIGHT, HIDDEN};
    public static final String[] PLACE_LABELS = {"Auto", "Centre", "Left", "Right", "Hidden"};
    /** What each place does, in the words of Settings' row (dev.peanuts.ui.LibrarySettings) */
    public static final String[] PLACE_LINES = {"in the middle, or at the right when that makes the overlay much larger", "in the middle, the overlay on both sides",
            "at the left, the overlay at its right", "at the right, the overlay at its left", "no companion, the overlay takes the whole room"};
    /** The on-screen controls' touch room (engine/host/android/input_map.c STICK_GRAB, DPAD_GRAB), and the margin (dp) kept around it */
    static final float STICK_GRAB = 1.4f, DPAD_GRAB = 1.3f, KEEP_DP = 4f;
    /** The band's short side the companion needs (dp): about 4 cm */
    static final float MIN_DP = 250f;
    /** Auto takes Right over Centre when the stats' text is that many times larger there */
    static final float AUTO_RIGHT = 1.25f;
    /** The companion shrinks while the stats' text would be under this many times its size of today */
    static final float SHRINK_UNTIL = 2f, SHRINK_STEP = 0.98f;
    /** The stats alone in a band under MIN_DP: only when their text is at least this many times today's */
    static final float ALONE_MIN = 1.5f;
    /** Columns a zone may take: beside the companion, and for the stats alone */
    static final int COLUMNS = 3, COLUMNS_ALONE = 6;
    /** The bands the host draws at most (engine/peanuts/peanuts_graph.h PN_BANDS_MAX) */
    static final int MAX_BANDS = 64;
    /** The rows of plain background added under the block: the zones' fill is drawn from them */
    static final int FILL_ROWS = 4;
    static final int FILL = 0xFF111418;
    /** A zone's margin (dp) and the change of scale that makes the block drawn again */
    static final float PAD_DP = 6f, RESCALE = 0.03f;
    /** The block the host takes (nxhost_overlay_set: at most 4096 on a side); kept under it and under this many pixels */
    static final int BLOCK_SIDE_MAX = 4000, BLOCK_AREA_MAX = 2_500_000;
    /** The companion's page shape before the page has a size (the runtime's 1240 x 1080 canvas) */
    static final float PAGE_ASPECT = 1240f / 1080f;

    // ---- What this run knows (UI thread) ----
    private static Activity game;
    private static FrameLayout root;
    private static View controls;
    private static String titleId;
    private static int winW, winH;
    private static final Rect pic = new Rect();
    private static CompanionPage page;
    private static View pageView;
    private static boolean companionLoaded, pageRunning, away;
    private static boolean perfs;   // the overlay's stats block is drawn by the host now (Overlay.Block.host)
    /** The game's Companion screen is This screen: decided at the game's start (on), kept for the run, as the companion's loading was; null = not decided yet */
    private static Boolean onForRun;
    /** The on-screen controls while they show (TouchControls.apply): each control's square, and the show / hide button's; empty = none */
    private static final List<Rect> keep = new ArrayList<>();
    private static boolean pageSent;
    /** The lines of the last block drawn, at its size of today (scale 1): top, height, left, right relative to the first line's top and the block's left */
    private static float[] lineTop = new float[0], lineH = new float[0], lineL = new float[0], lineR = new float[0];
    private static boolean measured;
    /** The scale the block is drawn at now (1 = today's size), and the one the plan wants */
    private static float drawScale = 1f, wantScale = 1f;
    private static boolean bandsSent, stale, drewBands;
    /** The first fill row in the block the host has now (drawn), -1 = none */
    private static int fillAt = -1;
    /** Slot 1's Overlay.Block.host and the last text it drew (unscaled): the block drawn again at once after a turn or a fold, not at the overlay's next tick */
    private static java.util.function.Function<CharSequence, Boolean> blockAgain;
    private static CharSequence lastText;
    private static boolean againPosted;
    private static Plan plan;
    private static Drawable pill;
    private static TextView pillOf;

    /** One zone of the stats: a rectangle of the window, the lines [from, to) and how many columns */
    static final class Zone {
        final Rect r; final int from, to, cols; final int[][] groups;
        Zone(Rect r, int from, int to, int cols, int[][] groups) { this.r = r; this.from = from; this.to = to; this.cols = cols; this.groups = groups; }
    }

    /** The layout: the companion's rectangle (null: none), the stats' zones, the stats' scale; what the panel says about it */
    static final class Plan {
        Rect companion;
        final List<Zone> zones = new ArrayList<>();
        float scale = 1f;
        String note = "";
    }

    // ---- The switch: the game's Second screen ----

    /** The game's Companion screen is This screen, as the settings say now (the launcher's rows) */
    public static boolean chosen(Context c, String id) { return CompanionSection.FREE.equals(CompanionSection.secondScreen(c, id)); }

    /**
     * The game's Companion screen is This screen for this run: what it was at the game's start, whatever changes meanwhile (the setting, a second display connected), so
     * the companion's loading, its place and the in-game panel agree until the game ends. Never on a TV (Screens.onTv)
     */
    public static boolean on(Activity a) {
        if (onForRun == null) {
            String id = String.valueOf(a.getIntent().getStringExtra("title_id"));
            onForRun = chosen(a, id) && !Screens.onTv(a);
            if (onForRun) Log.i(TAG, "free space: on for this run (Companion screen: This screen)");
        }
        return onForRun;
    }

    private static boolean active() { return game != null && root != null && titleId != null && on(game); }

    @SuppressWarnings("deprecation")
    private static SharedPreferences gamePrefs(Context c) { return c.getSharedPreferences(PREFS_GAME, Context.MODE_MULTI_PROCESS); }
    private static String placeKey(String id) { return KEY_PLACE + "@" + id; }

    /** The game's place (the in-game panel), else Settings › Screens › Companion's place (PeanutsPrefs.freeSpacePlace) */
    static String place(Context c, String id) {
        String p = gamePrefs(c).getString(placeKey(id), null);
        if (p == null) p = PeanutsPrefs.freeSpacePlace(c);
        for (String k : PLACES) if (k.equals(p)) return p;
        return AUTO;
    }

    /** The in-game panel's pick, kept for this game; commit, as upstream's Prefs: Stop ends the game's process, which could drop a write still queued */
    static void place(Context c, String id, String p) { gamePrefs(c).edit().putString(placeKey(id), p).commit(); }

    // ---- The hooks ----

    /** GameActivity.onCreate (PEANUTS hook): the game's window, its root and the on-screen controls the companion's touch view goes above */
    public static void attach(Activity a, FrameLayout r, View c) {
        game = a; root = r; controls = c;
        titleId = String.valueOf(a.getIntent().getStringExtra("title_id"));
        on(a);   // decided now, for the run
        measured = false; drawScale = wantScale = 1f; plan = null; perfs = false; stale = true;
        r.addOnLayoutChangeListener((v, l, t, rr, b, ol, ot, or, ob) -> { if (rr - l != ol - or || b - t != ob - ot) replan(); });
    }

    /** TouchControls.layout (PEANUTS hook): the window's size and the picture's rectangle there, normalized (PictureFit.rect) */
    public static void picture(int w, int h, float x, float y, float pw, float ph) {
        Rect p = new Rect(Math.round(x * w), Math.round(y * h), Math.round((x + pw) * w), Math.round((y + ph) * h));
        if (w == winW && h == winH && p.equals(pic)) return;
        winW = w; winH = h; pic.set(p);
        replan();
    }

    /** GameActivity's window insets listener (PEANUTS hook): the cutout may have changed side with the window's size the same (a half turn) */
    public static void insets() { if (game != null) replan(); }

    /**
     * TouchControls.apply (PEANUTS hook): the on-screen controls, shown or not (n controls of kind (TouchControls BUTTON, STICK, DPAD) at cx, cy of radius r, in
     * the window's pixels), and the show / hide button {x, y, radius of its touch area} or null. Each keeps the room its touches are taken in (the host takes a stick
     * up to STICK_GRAB times its radius, the cross up to DPAD_GRAB: engine/host/android/input_map.c hit), plus KEEP_DP, so a thumb at a control's edge still reaches it
     */
    public static void controls(boolean shown, int n, int[] kind, float[] cx, float[] cy, float[] r, float[] toggle) {
        List<Rect> k = new ArrayList<>();
        float m = game != null ? KEEP_DP * density() : 0;
        if (shown) for (int i = 0; i < n && i < cx.length; i++) k.add(square(cx[i], cy[i], r[i] * grab(kind != null && i < kind.length ? kind[i] : 0) + m));
        if (toggle != null && toggle.length >= 3) k.add(square(toggle[0], toggle[1], toggle[2] + m));
        if (k.equals(keep)) return;
        keep.clear(); keep.addAll(k);
        if (game != null) replan();
    }

    /** How far from its centre a control of this kind takes a touch, times its radius (input_map.c STICK_GRAB, DPAD_GRAB; a button: its radius) */
    static float grab(int kind) { return kind == 1 ? STICK_GRAB : kind == 2 ? DPAD_GRAB : 1f; }

    private static Rect square(float x, float y, float r) { return new Rect((int) Math.floor(x - r), (int) Math.floor(y - r), (int) Math.ceil(x + r), (int) Math.ceil(y + r)); }

    /** Companion.show (decide or back): the companion is loaded and goes into the game's window */
    public static void showCompanion(Activity a, String gameName) {
        if (a != game || root == null) return;
        companionLoaded = true;
        away = false;
        if (page == null) {
            page = new CompanionPage(a, null, gameName);
            page.onPageSize = FreeSpace::replan;
            pageView = page.create();
            pageView.setVisibility(View.GONE);
            int at = controls != null && controls.getParent() == root ? root.indexOfChild(controls) + 1 : root.getChildCount();
            root.addView(pageView, at, new FrameLayout.LayoutParams(0, 0, Gravity.TOP | Gravity.START));
            Log.i(TAG, "companion in the free space of the game's screen, drawn by the host's present, place " + place(a, titleId));
        }
        replan();
    }

    /** Companion.away: the game left the foreground */
    public static void away() {
        away = true;
        runPage(false);
    }

    /** Companion.stop: the game ends */
    public static void stop() {
        runPage(false);
        if (pageView != null && pageView.getParent() == root && root != null) root.removeView(pageView);
        page = null; pageView = null; companionLoaded = false; away = false; placePosted = false;
        sendBands(null, 0);
        sendPage(null);
        plan = null; game = null; root = null; controls = null; onForRun = null; fillAt = -1; blockAgain = null; lastText = null;
    }

    private static void runPage(boolean on) {
        if (page == null || on == pageRunning) return;
        pageRunning = on;
        if (on) page.start(); else page.stop();
    }

    /**
     * Overlay.Block.host (PEANUTS hook): whether slot 1's stats are drawn by the host now, and that block's host (called again with its last text after a turn). True =
     * the block must be drawn again (the layout changed its scale)
     */
    public static boolean perfs(int slot, boolean on, java.util.function.Function<CharSequence, Boolean> host) {
        if (slot != 1) return false;
        blockAgain = host;
        if (on != perfs) { perfs = on; replan(); }
        boolean s = stale;
        stale = false;
        return s;
    }

    /** Overlay.Block.draw (PEANUTS hook): the text to draw, larger for the free space, and the block's pill off there (the zone has its own background) */
    public static CharSequence text(int slot, TextView view, CharSequence t) {
        if (slot != 1) return t;
        lastText = t;
        boolean bands = plan != null && !plan.zones.isEmpty();
        if (pillOf != view) { pillOf = view; pill = view.getBackground(); }
        Drawable want = bands ? null : pill;
        if (view.getBackground() != want) view.setBackground(want);
        drawScale = bands ? wantScale : 1f;
        drewBands = bands;
        if (!bands || t == null || Math.abs(drawScale - 1f) < 1e-3) return t;
        SpannableStringBuilder s = new SpannableStringBuilder(t);
        s.setSpan(new RelativeSizeSpan(drawScale), 0, s.length(), Spanned.SPAN_INCLUSIVE_INCLUSIVE);
        return s;
    }

    /** Overlay.Block.draw (PEANUTS hook): the rows of plain background the block gets under its text, for the zones' fill */
    public static int fillRows(int slot) { return slot == 1 && plan != null && !plan.zones.isEmpty() ? FILL_ROWS : 0; }

    /**
     * Overlay.Block.draw (PEANUTS hook), the block drawn in its bitmap (text at inL, inT, w x h; the bitmap bw wide): its lines are measured, the fill rows painted,
     * and the bands handed to the host
     */
    public static void drawn(int slot, TextView view, Canvas canvas, int inL, int inT, int w, int h, int bw) {
        if (slot != 1 || !active()) return;   // off for this run: nothing measured, nothing sent
        Layout lay = view.getLayout();
        int n = lay == null ? 0 : lay.getLineCount();
        float[] top, hh, l, r;
        int pt = view.getTotalPaddingTop(), pl = view.getTotalPaddingLeft();
        if (n <= 0 || n > MAX_BANDS - 4) {   // no text lines (another drawing someday), or too many: the block as one line
            top = new float[] {inT}; hh = new float[] {h}; l = new float[] {inL}; r = new float[] {inL + w};
            n = 1;
        } else {
            top = new float[n]; hh = new float[n]; l = new float[n]; r = new float[n];
            for (int i = 0; i < n; i++) {
                top[i] = inT + pt + lay.getLineTop(i);
                hh[i] = lay.getLineBottom(i) - lay.getLineTop(i);
                l[i] = Math.max(0, inL + pl + lay.getLineLeft(i) - 2);   // 2 px: the text's shadow
                r[i] = Math.min(bw, inL + pl + lay.getLineRight(i) + 2);
            }
        }
        // today's size: divided by the scale it was drawn at
        float s = drawScale > 0 ? drawScale : 1f;
        float[] t1 = new float[n], h1 = new float[n], l1 = new float[n], r1 = new float[n];
        float minL = Float.MAX_VALUE;
        for (int i = 0; i < n; i++) minL = Math.min(minL, l[i]);
        for (int i = 0; i < n; i++) { t1[i] = (top[i] - top[0]) / s; h1[i] = hh[i] / s; l1[i] = (l[i] - minL) / s; r1[i] = (r[i] - minL) / s; }
        boolean changed = !measured || n != lineH.length || differs(h1, lineH) || differs(r1, lineR) || differs(l1, lineL);
        lineTop = t1; lineH = h1; lineL = l1; lineR = r1; measured = true;
        if (changed) plan = makePlan();
        applyCompanion();
        boolean want = plan != null && !plan.zones.isEmpty();
        if (want != drewBands || want && Math.abs(wantScale / drawScale - 1f) > RESCALE) stale = true;   // drawn for another layout: again at the next tick
        if (!want || !drewBands) { fillAt = -1; sendBands(null, 0); return; }
        int fillY = inT + h;
        fillAt = fillY;
        Paint p = new Paint();
        p.setColor(FILL);
        canvas.drawRect(0, fillY, Math.min(bw, 8), fillY + FILL_ROWS, p);
        int[] out = new int[MAX_BANDS * 8];
        // before the block reaches the host (Native.overlaySet, just after this): the host then keeps the block's rows where they were measured (peanuts_ovl_block)
        sendBands(out, bands(plan, top, hh, l, r, fillY, out));
    }

    private static boolean differs(float[] a, float[] b) {
        if (a.length != b.length) return true;
        for (int i = 0; i < a.length; i++) if (Math.abs(a[i] - b[i]) > 1.5f) return true;
        return false;
    }

    private static void sendBands(int[] b, int n) {
        if (n <= 0 && !bandsSent) return;
        try { Bridge.overlayBands(b, n, winW, winH); bandsSent = n > 0; } catch (UnsatisfiedLinkError e) { bandsSent = false; }
    }

    /** Something the layout depends on changed: a new plan, the companion moved, the block drawn again at its next tick */
    static void replan() {
        if (game == null) return;
        Plan was = plan;
        plan = makePlan();
        applyCompanion();
        boolean bandsWere = was != null && !was.zones.isEmpty(), bandsNow = plan != null && !plan.zones.isEmpty();
        boolean moved = bandsWere != bandsNow || bandsNow && !sameZones(was, plan);
        if (moved || Math.abs(wantScale - drawScale) / drawScale > RESCALE) stale = true;
        if (!bandsNow) { sendBands(null, 0); return; }   // back to its corner at once
        if (!moved) return;
        // The bands the host has were laid out for the window before (a fold, a turn): until the block is drawn again for the new layout (drawAgainSoon, once this
        // turn's layouts are done), the new zones get only their plain background, so no line stays over the picture and the block, larger than today, does not go
        // back to its corner either
        if (fillAt < 0 || !drewBands) { sendBands(null, 0); drawAgainSoon(); return; }
        int[] out = new int[MAX_BANDS * 8];
        int n = 0;
        for (Zone z : plan.zones) if (n < MAX_BANDS) put(out, n++, z.r.left, z.r.top, z.r.width(), z.r.height(), 0, fillAt, 4, FILL_ROWS);
        sendBands(out, n);
        drawAgainSoon();
    }

    /** The stats block drawn again for the new layout once this turn's layouts are done (the picture, the controls and the insets each lay it out again), not at
     *  the overlay's next tick (up to 0.5 s later) */
    private static void drawAgainSoon() {
        if (againPosted || root == null) return;
        againPosted = true;
        root.post(() -> {
            againPosted = false;
            if (blockAgain != null && lastText != null && active() && stale) blockAgain.apply(lastText);
        });
    }

    private static boolean sameZones(Plan a, Plan b) {
        if (a.zones.size() != b.zones.size()) return false;
        for (int i = 0; i < a.zones.size(); i++) if (!a.zones.get(i).r.equals(b.zones.get(i).r) || a.zones.get(i).cols != b.zones.get(i).cols) return false;
        return true;
    }

    private static void applyCompanion() {
        if (pageView == null) return;
        Rect c = plan != null ? plan.companion : null;
        boolean show = c != null && !away;
        placeView();
        sendPage(show ? c : null);   // the present draws the page there, or stops
        runPage(show);   // not shown: Bridge.present(false), the runtime skips its sampling and its page
    }

    private static boolean placePosted;
    /**
     * The touch view at the companion's rectangle. Not during the window's layout pass (a turn or a fold lays the controls out in it, TouchControls.onSizeChanged,
     * and they lay this out again): there the window lays the view out with its new margins but its size of before (it was measured before the change), and the
     * second pass Android runs for the change leaves it at that size. The companion then kept the size of the other orientation, over the picture and the stats
     * (seen on the Z Fold, 2026-11-24). So within a layout pass, the view is placed right after it
     */
    private static void placeView() {
        if (pageView == null) return;
        if (root != null && (root.isInLayout() || pageView.isInLayout())) {
            if (!placePosted) { placePosted = true; root.post(() -> { placePosted = false; placeView(); }); }
            return;
        }
        Rect c = plan != null ? plan.companion : null;
        boolean show = c != null && !away;
        if (show) {
            FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) pageView.getLayoutParams();
            if (lp.leftMargin != c.left || lp.topMargin != c.top || lp.width != c.width() || lp.height != c.height()) {
                lp.leftMargin = c.left; lp.topMargin = c.top; lp.width = c.width(); lp.height = c.height();
                pageView.setLayoutParams(lp);
            }
        }
        if ((pageView.getVisibility() == View.VISIBLE) != show) pageView.setVisibility(show ? View.VISIBLE : View.GONE);
    }

    private static final Rect pageAt = new Rect();
    private static int pageW, pageH;   // the window size the page was sent for
    private static void sendPage(Rect c) {
        if (c == null ? !pageSent : pageSent && c.equals(pageAt) && pageW == winW && pageH == winH) return;   // the window's size too: the host scales the page by it
        try {
            if (c == null) Bridge.pageRect(0, 0, 0, 0, 0, 0); else Bridge.pageRect(c.left, c.top, c.width(), c.height(), winW, winH);
            pageSent = c != null;
            if (c != null) { pageAt.set(c); pageW = winW; pageH = winH; }
        } catch (UnsatisfiedLinkError e) { pageSent = false; }
    }

    // ---- The plan ----

    private static float density() { return game.getResources().getDisplayMetrics().density; }

    private static float pageAspect() {
        int w = Bridge.pageWidth(), h = Bridge.pageHeight();
        return w > 0 && h > 0 ? (float) w / h : PAGE_ASPECT;
    }

    /** The free band: the largest part of the window outside the picture, less the display cutout where it reaches an edge; single = the picture touches the opposite
     *  edge (the picture at the top or bottom, or left or right: one band, not two) */
    static Rect band(int w, int h, Rect p, Rect safe, boolean[] single) {
        if (w <= 0 || h <= 0 || p.isEmpty()) return null;
        Rect[] parts = {new Rect(0, 0, w, p.top), new Rect(0, p.bottom, w, h), new Rect(0, 0, p.left, h), new Rect(p.right, 0, w, h)};
        int best = -1; long area = 0;
        for (int i = 0; i < 4; i++) { long a = (long) parts[i].width() * parts[i].height(); if (a > area) { area = a; best = i; } }
        if (best < 0) return null;
        Rect opposite = parts[best ^ 1];
        single[0] = opposite.width() <= 1 || opposite.height() <= 1;
        Rect b = parts[best];
        if (safe != null) {
            if (b.left < safe.left) b.left = safe.left;
            if (b.top < safe.top) b.top = safe.top;
            if (b.right > w - safe.right) b.right = w - safe.right;
            if (b.bottom > h - safe.bottom) b.bottom = h - safe.bottom;
        }
        return b.isEmpty() ? null : b;
    }

    /**
     * The largest rectangle of band b that none of the rectangles in keep overlaps (the on-screen controls): its edges are b's or those of the controls, so every pair
     * of left and right edges is tried, with the tallest free run of rows between them. null when nothing is left. b itself when nothing overlaps it
     */
    static Rect clear(Rect b, List<Rect> keep) {
        List<Rect> in = new ArrayList<>();
        for (Rect k : keep) if (Rect.intersects(k, b)) in.add(k);
        if (in.isEmpty()) return new Rect(b);
        List<Integer> xs = new ArrayList<>();
        xs.add(b.left); xs.add(b.right);
        for (Rect k : in) { if (k.left > b.left && k.left < b.right) xs.add(k.left); if (k.right > b.left && k.right < b.right) xs.add(k.right); }
        java.util.Collections.sort(xs);
        Rect best = null; long bestA = 0;
        for (int i = 0; i < xs.size(); i++) for (int j = i + 1; j < xs.size(); j++) {
            int x0 = xs.get(i), x1 = xs.get(j);
            if (x1 <= x0) continue;
            List<int[]> ys = new ArrayList<>();   // the rows the controls between x0 and x1 take
            for (Rect k : in) if (k.left < x1 && k.right > x0) ys.add(new int[] {Math.max(b.top, k.top), Math.min(b.bottom, k.bottom)});
            ys.sort((p, q) -> Integer.compare(p[0], q[0]));
            int at = b.top;
            for (int[] y : ys) {
                if (y[0] > at) { long a = (long) (x1 - x0) * (y[0] - at); if (a > bestA) { bestA = a; best = new Rect(x0, at, x1, y[0]); } }
                at = Math.max(at, y[1]);
            }
            if (b.bottom > at) { long a = (long) (x1 - x0) * (b.bottom - at); if (a > bestA) { bestA = a; best = new Rect(x0, at, x1, b.bottom); } }
        }
        return best;
    }

    private static Rect safeInsets() {
        WindowInsets in = root != null ? root.getRootWindowInsets() : null;
        DisplayCutout cut = in != null ? in.getDisplayCutout() : null;
        return cut == null ? null : new Rect(cut.getSafeInsetLeft(), cut.getSafeInsetTop(), cut.getSafeInsetRight(), cut.getSafeInsetBottom());
    }

    private static Plan makePlan() {
        if (!active() || winW <= 0 || winH <= 0) return null;
        boolean[] single = new boolean[1];
        Rect whole = band(winW, winH, pic, safeInsets(), single);
        Rect b = whole == null ? null : clear(whole, keep);
        Plan pl = new Plan();
        float d = density();
        if (b == null) { pl.note = whole == null ? "No room around the picture." : "The on-screen controls take the room around the picture."; return pl; }
        String byControls = b.equals(whole) ? "" : " The on-screen controls keep their part.";
        boolean companion = companionLoaded && pageView != null && !HIDDEN.equals(place(game, titleId));
        float[] h1 = measured ? lineH : estimateH(d), w1 = measured ? widths() : estimateW(d, h1.length);
        float[] l1 = measured ? lineL : new float[h1.length];
        Layouts lays = new Layouts(h1, w1, l1, PAD_DP * d);
        int shortSide = Math.min(b.width(), b.height());
        int freeDp = Math.round(shortSide / d);
        if (shortSide >= MIN_DP * d) {
            if (companion) companionPlan(pl, b, d, lays, perfs);
            else if (perfs) {
                Zone z = lays.zone(b, 0, h1.length, COLUMNS_ALONE);
                if (z != null && lays.lastScale >= 1f) { pl.zones.add(z); pl.scale = lays.lastScale; }
            }
            pl.note = String.format(Locale.ROOT, "Room around the picture: %d dp.", freeDp) + byControls;
        } else {
            if (perfs && single[0]) {
                Zone z = lays.zone(b, 0, h1.length, COLUMNS_ALONE);
                if (z != null && lays.lastScale >= ALONE_MIN) { pl.zones.add(z); pl.scale = lays.lastScale; }
            }
            pl.note = String.format(Locale.ROOT, "Room around the picture: %d dp of the %d dp the companion needs. A smaller picture (Size) or the picture at the top or bottom (Position) makes room.",
                    freeDp, Math.round(MIN_DP)) + byControls;
        }
        wantScale = clampScale(pl.scale, w1, h1);
        pl.scale = wantScale;
        return pl;
    }

    /** The companion in the band at its place, and the stats beside it (the rule in the class comment) */
    private static void companionPlan(Plan pl, Rect b, float d, Layouts lays, boolean withPerfs) {
        boolean wide = b.width() >= b.height();
        int len = wide ? b.width() : b.height(), across = wide ? b.height() : b.width();
        float a = pageAspect();
        // along the band and across it: the companion's full height in a wide band, its full width in a tall one
        float cAcross = across, cAlong = wide ? across * a : across / a;
        if (cAlong > len) { cAlong = len; cAcross = wide ? len / a : len * a; }
        final float fullAlong = cAlong, fullAcross = cAcross;
        String want = place(game, titleId);
        int n = lays.h.length;
        int half = lays.halves(0, n);
        String chosenPlace = CENTRE;
        float f = 0;
        List<Zone> zones = new ArrayList<>();
        while (withPerfs) {
            int ca = Math.round(cAlong);
            // Centre: a zone each side; Right: the companion at the end, one zone before it; Left: after it
            int side = (len - ca) / 2;
            Zone zc1 = lays.zone(sub(b, wide, 0, side), 0, half, COLUMNS);
            float fc1 = lays.lastScale;
            Zone zc2 = lays.zone(sub(b, wide, side + ca, len - side - ca), half, n, COLUMNS);
            float fc2 = lays.lastScale;
            float fc = zc1 != null && zc2 != null ? Math.min(fc1, fc2) : 0;
            Zone zr = lays.zone(sub(b, wide, 0, len - ca), 0, n, COLUMNS);
            float fr = zr != null ? lays.lastScale : 0;
            Zone zl = lays.zone(sub(b, wide, ca, len - ca), 0, n, COLUMNS);
            String p = AUTO.equals(want) ? (fr > AUTO_RIGHT * fc ? RIGHT : CENTRE) : want;
            zones.clear();
            if (CENTRE.equals(p)) { f = fc; if (zc1 != null) zones.add(zc1); if (zc2 != null) zones.add(zc2); }
            else if (RIGHT.equals(p)) { f = fr; if (zr != null) zones.add(zr); }
            else { f = fr; if (zl != null) zones.add(zl); }
            chosenPlace = p;
            if (f >= SHRINK_UNTIL || Math.min(cAlong, cAcross) * SHRINK_STEP < MIN_DP * d) break;
            cAlong *= SHRINK_STEP; cAcross *= SHRINK_STEP;
        }
        if (!withPerfs) chosenPlace = AUTO.equals(want) ? CENTRE : want;
        if (withPerfs && f < 1f) {   // the stats would be smaller than today: the companion alone, at its full size
            zones.clear();
            chosenPlace = AUTO.equals(want) ? CENTRE : want;
            cAlong = fullAlong; cAcross = fullAcross;
        }
        int ca = Math.round(cAlong), cx = Math.round(cAcross);
        int along0 = CENTRE.equals(chosenPlace) ? (len - ca) / 2 : RIGHT.equals(chosenPlace) ? len - ca : 0;
        int across0 = (across - cx) / 2;
        pl.companion = wide ? new Rect(b.left + along0, b.top + across0, b.left + along0 + ca, b.top + across0 + cx)
                : new Rect(b.left + across0, b.top + along0, b.left + across0 + cx, b.top + along0 + ca);
        pl.zones.addAll(zones);
        pl.scale = zones.isEmpty() ? 1f : f;
    }

    /** The part of band b from `from`, `len` long along it (x in a wide band, y in a tall one), its full size across */
    private static Rect sub(Rect b, boolean wide, int from, int len) {
        if (len <= 0) return new Rect();
        return wide ? new Rect(b.left + from, b.top, b.left + from + len, b.bottom) : new Rect(b.left, b.top + from, b.right, b.top + from + len);
    }

    private static float[] widths() {
        float[] w = new float[lineR.length];
        for (int i = 0; i < w.length; i++) w[i] = lineR[i] - lineL[i];
        return w;
    }

    /** Before the first block is measured: about 12 lines of 8 sp, 16 characters wide (the table at 100 %) */
    private static float[] estimateH(float d) { float[] h = new float[12]; java.util.Arrays.fill(h, 8 * 1.2f * d); h[0] *= 1.5f; return h; }
    private static float[] estimateW(float d, int n) { float[] w = new float[n]; java.util.Arrays.fill(w, 16 * 0.6f * 8 * d); return w; }

    private static float clampScale(float s, float[] w1, float[] h1) {
        if (s <= 0) return 1f;
        float bw = 0, bh = 0;
        for (float v : w1) bw = Math.max(bw, v);
        for (float v : h1) bh += v;
        if (bw > 0) s = Math.min(s, BLOCK_SIDE_MAX / bw);
        if (bh > 0) s = Math.min(s, BLOCK_SIDE_MAX / bh);
        if (bw > 0 && bh > 0) s = Math.min(s, (float) Math.sqrt(BLOCK_AREA_MAX / (bw * bh)));
        return s;
    }

    /** The fitting of lines into zones, at today's size (heights h, widths w, left edges l) */
    static final class Layouts {
        final float[] h, w, l; final float pad;
        float lastScale;
        Layouts(float[] h, float[] w, float[] l, float pad) { this.h = h; this.w = w; this.l = l; this.pad = pad; }

        /** Where lines [from, to) are cut in two at the most equal heights: the first line of the second part */
        int halves(int from, int to) {
            if (to - from < 2) return to;
            float tot = 0; for (int i = from; i < to; i++) tot += h[i];
            float acc = 0, best = Float.MAX_VALUE; int at = from + 1;
            for (int i = from + 1; i < to; i++) { acc += h[i - 1]; float dd = Math.abs(acc - tot / 2); if (dd < best) { best = dd; at = i; } }
            return at;
        }

        /** Lines [from, to) in k groups, in their order, at about equal heights */
        int[][] split(int from, int to, int k) {
            float tot = 0; for (int i = from; i < to; i++) tot += h[i];
            float target = tot / k, acc = 0;
            List<int[]> out = new ArrayList<>();
            int start = from;
            for (int i = from; i < to; i++) {
                if (i > start && out.size() < k - 1 && Math.abs(acc + h[i] - target * (out.size() + 1)) > Math.abs(acc - target * (out.size() + 1))) {
                    out.add(new int[] {start, i}); start = i;
                }
                acc += h[i];
            }
            out.add(new int[] {start, to});
            return out.toArray(new int[0][]);
        }

        /** The scale lines [a, b) take in a column of cw x ch: as large as fits in width and in height, with the zone's margin */
        float fit(float cw, float ch, int a, int b) {
            float gh = 0, gw = 0, minL = Float.MAX_VALUE, maxR = 0;
            for (int i = a; i < b; i++) { gh += h[i]; minL = Math.min(minL, l[i]); maxR = Math.max(maxR, l[i] + w[i]); }
            gw = maxR - minL;
            if (gh <= 0 || gw <= 0) return 0;
            return Math.max(0, Math.min((cw - 2 * pad) / gw, (ch - 2 * pad) / gh));
        }

        /** The zone r for lines [from, to): the number of columns (1..kmax) that gives the largest text (a column more only for 5 % more); lastScale its scale */
        Zone zone(Rect r, int from, int to, int kmax) {
            lastScale = 0;
            if (r.isEmpty() || to <= from) return null;
            Zone best = null; float bestF = 0;
            for (int k = 1; k <= Math.min(kmax, to - from); k++) {
                int[][] g = split(from, to, k);
                if (g.length < k) continue;
                float f = Float.MAX_VALUE;
                for (int[] c : g) f = Math.min(f, fit(r.width() / (float) k, r.height(), c[0], c[1]));
                if (best == null || f > bestF * 1.05f) { best = new Zone(new Rect(r), from, to, k, g); bestF = f; }
            }
            lastScale = bestF;
            return bestF > 0 ? best : null;
        }
    }

    /**
     * The bands for the host, from the block as drawn (each line's top, height, left and right in the bitmap): first each zone's background (from the fill rows at
     * fillY), then each line, at its size in the bitmap, in its column: the column's lines share one left edge (the widest line's room centred in the column), and the
     * height left over is spread between them. A line that does not fit is cut to the zone. How many bands were written into out (8 ints each)
     */
    static int bands(Plan pl, float[] top, float[] hh, float[] l, float[] r, int fillY, int[] out) {
        int n = 0;
        for (Zone z : pl.zones) {
            if (n >= MAX_BANDS) break;
            put(out, n++, z.r.left, z.r.top, z.r.width(), z.r.height(), 0, fillY, 4, FILL_ROWS);
        }
        float pad = PAD_DP * (game != null ? density() : 1f);
        for (Zone z : pl.zones) {
            float colW = z.r.width() / (float) z.cols;
            for (int c = 0; c < z.groups.length; c++) {
                int a = z.groups[c][0], b = z.groups[c][1];
                if (b > top.length) continue;
                float sumH = 0, minL = Float.MAX_VALUE, maxR = 0;
                for (int i = a; i < b; i++) { sumH += hh[i]; minL = Math.min(minL, l[i]); maxR = Math.max(maxR, r[i]); }
                float room = z.r.height() - 2 * pad - sumH, gap = b > a ? Math.max(0, room) / (b - a) : 0;
                float x0 = z.r.left + c * colW + Math.max(pad, (colW - (maxR - minL)) / 2);
                float y = z.r.top + pad + gap / 2;
                for (int i = a; i < b && n < MAX_BANDS; i++) {
                    int sx = Math.round(minL), sy = Math.round(top[i]), sw = Math.round(maxR - minL), sh = Math.round(hh[i]);
                    int dx = Math.round(x0), dy = Math.round(y);
                    // cut to the zone: the band's own part with it
                    int cutW = Math.min(sw, z.r.right - dx), cutH = Math.min(sh, z.r.bottom - dy);
                    if (cutW > 0 && cutH > 0 && dy >= z.r.top) put(out, n++, dx, dy, cutW, cutH, sx, sy, cutW, cutH);
                    y += hh[i] + gap;
                }
            }
        }
        return n;
    }

    private static void put(int[] o, int i, int dx, int dy, int dw, int dh, int sx, int sy, int sw, int sh) {
        int k = i * 8;
        o[k] = dx; o[k + 1] = dy; o[k + 2] = dw; o[k + 3] = dh; o[k + 4] = sx; o[k + 5] = sy; o[k + 6] = sw; o[k + 7] = sh;
    }

    // ---- The in-game panel ----

    /** SidePanel.display (PEANUTS hook), under its Companion heading when this run's Companion screen is This screen: where the companion goes, live and kept for this
     *  game, and how much room there is. The notes look like the panel's own (SidePanel.note: 12 sp, light grey), so PanelPolish takes them as notes */
    public static void rows(Activity act, LinearLayout box, String id) {
        box.addView(note(act, "Where the companion goes around the picture. Changes now, kept for this game."));
        RadioGroup g = new RadioGroup(act);
        String cur = place(act, id);
        for (int i = 0; i < PLACES.length; i++) {
            RadioButton b = new RadioButton(act);
            b.setText(PLACE_LABELS[i]);
            b.setId(3500 + i);
            g.addView(b);
            if (PLACES[i].equals(cur)) b.setChecked(true);
        }
        box.addView(g);
        TextView room = note(act, plan != null ? plan.note : "The room around the picture is measured once the game shows its picture.");
        g.setOnCheckedChangeListener((gr, bid) -> {
            int i = bid - 3500;
            if (i < 0 || i >= PLACES.length) return;
            place(act, id, PLACES[i]);
            replan();
            if (plan != null) room.setText(plan.note);
        });
        box.addView(room);
    }

    private static TextView note(Activity act, String t) {
        TextView n = new TextView(act);
        n.setText(t);
        n.setTextSize(12);
        n.setTextColor(android.graphics.Color.LTGRAY);
        return n;
    }
}
