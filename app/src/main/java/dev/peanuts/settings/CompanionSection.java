package dev.peanuts.settings;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.LinearLayout;

import java.io.File;
import java.io.IOException;

/**
 * The Companion section of a game's page (its Game tab, GameSettings.build; a hook, HOOKS.md): the companion's row (dev.peanuts.ui.KitRows), and where the companion
 * shows ("Show the companion": On / This screen / Off, kept in the "peanuts" prefs as second_screen_&lt;title ID&gt; for dev.peanuts.companion.Companion to read).
 * Not set, Settings › Screens › Companion screen decides: This screen on a large screen, Off, or else On (upstream's default on every device: a second screen
 * shows it, else a TV, Companion beside the game or the in-game menu's Companion row). This screen: the companion and the overlay's stats in the room around the
 * picture on the game's own screen (dev.peanuts.FreeSpace). Rows are upstream's Ui.Setting and Ui.button, reached through SectionUi.
 */
public final class CompanionSection {
    public static final String PREFS = "peanuts", KEY_SECOND_SCREEN = "second_screen_", PHYSICAL = "physical", OFF = "off", FREE = "free";

    private CompanionSection() {}

    /** dev.peanuts.companion.Games.Entry.companionRoot for a game's pack folder: &lt;pack&gt;/../peanuts, or null without a pack */
    public static File root(String packDir) {
        return packDir == null || packDir.isEmpty() ? null : new File(new File(packDir).getParentFile(), "peanuts");
    }

    /**
     * The package folder in a companion root whose manifest names this title, null when none does. The app's own packs share one root (packs/peanuts holds
     * every game's package), so "the first folder there" is another game's companion as often as not. The rule is the runtime's (engine/peanuts/peanuts.c
     * rt_scan_root): a folder that is not hidden and not a swap's ".new" or ".old", whose dualscreen/manifest.json has this title_id in its first 4 KiB.
     * Reads a small file per folder: off the main thread, or once per render as the section does
     */
    public static String packageFor(File root, String titleId) {
        long want;
        try { want = Long.parseUnsignedLong(titleId == null ? "" : titleId.trim(), 16); } catch (NumberFormatException e) { return null; }
        String[] names = root == null ? null : root.list();
        if (names == null || want == 0) return null;
        java.util.Arrays.sort(names);
        for (String n : names) {
            if (n.startsWith(".") || n.endsWith(".new") || n.endsWith(".old")) continue;
            if (manifestTitle(new File(new File(root, n), "dualscreen/manifest.json")) == want) return n;
        }
        return null;
    }

    /** The title a package's manifest names (the hex digits of its first "title_id"), 0 when it names none or does not read */
    static long manifestTitle(File manifest) {
        byte[] b = new byte[4095];
        int n = 0;
        try (java.io.InputStream in = new java.io.FileInputStream(manifest)) {
            for (int k; n < b.length && (k = in.read(b, n, b.length - n)) > 0; ) n += k;
        } catch (IOException e) {
            return 0;
        }
        String head = new String(b, 0, n, java.nio.charset.StandardCharsets.ISO_8859_1);
        int at = head.indexOf("\"title_id\"");
        at = at < 0 ? -1 : head.indexOf('"', at + 10);
        if (at < 0) return 0;
        int from = at + 1;
        while (from < head.length() && Character.isWhitespace(head.charAt(from))) from++;
        if (head.startsWith("0x", from) || head.startsWith("0X", from)) from += 2;
        int to = from;
        while (to < head.length() && to - from < 16 && Character.digit(head.charAt(to), 16) >= 0) to++;
        try { return to == from ? 0 : Long.parseUnsignedLong(head.substring(from, to), 16); } catch (NumberFormatException e) { return 0; }
    }

    public static String secondScreen(Context c, String titleId) {
        String v = prefs(c).getString(KEY_SECOND_SCREEN + titleId, null);
        if (v != null) return v;
        String all = dev.peanuts.PeanutsPrefs.companionScreen(c);   // not chosen: Settings › Screens › Companion screen
        if (all.equals(FREE)) return largeScreen(c) ? FREE : PHYSICAL;   // a phone's screen: too small around the picture, upstream's On
        return all.equals(OFF) ? OFF : PHYSICAL;   // upstream 0.1.10: On also without a second screen (a TV, Companion beside the game or the in-game menu shows it)
    }

    /** This screen large as the game starts (the platform's line, 600 dp on its short side: a tablet, a foldable's inner screen). On a phone's screen the room around the
     *  picture is too small for the companion, which would load for nothing (dev.peanuts.FreeSpace.MIN_DP): Settings' This screen applies to large screens only */
    public static boolean largeScreen(Context c) { return c.getResources().getConfiguration().smallestScreenWidthDp >= LARGE_SW_DP; }
    /** The platform's line between a phone and a large screen (dev.peanuts.app.GameOrientation.LARGE_SW_DP) */
    static final int LARGE_SW_DP = 600;

    /** Whether the user chose the title's Second screen (else {@link #secondScreen} is the device's default) */
    public static boolean secondScreenChosen(Context c, String titleId) { return prefs(c).contains(KEY_SECOND_SCREEN + titleId); }

    public static void secondScreen(Context c, String titleId, String v) {
        prefs(c).edit().putString(KEY_SECOND_SCREEN + titleId, v).apply();
    }

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences(PREFS, Context.MODE_MULTI_PROCESS); }

    /** The section: a label, the companion's row and the switch that shows it (dev.peanuts.ui.KitRows), and what the game's pack lacks for it */
    public static View view(Activity a, String titleId, String name, File companionRoot) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        SectionUi ui = new SectionUi(a);
        box.addView(ui.section("Companion"), SectionUi.lp(0, 12));
        dev.peanuts.ui.KitRows.companion(a, box, titleId, name);
        Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            String pkg = packageFor(companionRoot, titleId);
            // a pack built before the app kept the game's original code, which the last start could not add: the companion works with less, and only this row says so
            String[] notice = pkg == null ? null : dev.peanuts.pack.PackUpgrade.notice(a, titleId, new File(companionRoot, pkg));
            if (notice != null) main.post(() -> box.addView(ui.setting("⚠️", notice[0], notice[1], null), SectionUi.lp(0, 0)));
        }, "companion-pack").start();
        return box;
    }
}
