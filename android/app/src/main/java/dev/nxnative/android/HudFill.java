package dev.nxnative.android;

import java.io.File;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * PEANUTS(personal build fold11): the HUD fill overlay (dm/tools/hud_fill.py, pack.tsv hud_fill rows) for a start with Display › Fill. The profile's
 * layout_height_bl aspect rows (dm/host/aspect_plan.h) make the game's 2D layers 1280 x h for a screen taller than 16:9; the overlay made at Prepare for about
 * that h moves the HUD's edge elements to the layers' edges. It goes last in DM_ROMFS_OVERLAY: the player's mods and the scene overlay keep the files they have.
 * Nothing when the aspect plan in force (a DM_ASPECT_PLAN line of the player's wins over the profile's) has no layout_height_bl row for this main build: the
 * layers stay 720 high and the moved elements would be off the screen. No Android classes: the JVM test runs it.
 */
final class HudFill {
    private HudFill() {}

    /** How far the layer height may be from an overlay's (its elements then sit that much over half from the edges) */
    static final int NEAR = 48;
    private static final double K169 = 16.0 / 9.0;
    static final String ENV = "DM_ROMFS_OVERLAY";   // SceneRes.ENV (kept apart: the JVM test builds this class alone)

    /** The layers' height for a shape "w:h" (aspect_plan.h asp_shape and asp_layout_height): 720 for 16:9 or wider, 0 for no shape */
    static int layerHeight(String shape) {
        if (shape == null) return 0;
        String[] c = shape.split(":");
        if (c.length != 2) return 0;
        double a;
        try {
            int w = Integer.parseInt(c[0].trim()), h = Integer.parseInt(c[1].trim());
            if (w <= 0 || h <= 0) return 0;
            a = (double) w / h;
        } catch (NumberFormatException e) { return 0; }
        if (!(a > 0.4 && a < 4.0) || Math.abs(a - K169) < 0.02) return 0;
        return a < K169 - 0.02 ? (int) (Math.round(720.0 * K169 / a / 2.0) * 2) : 720;
    }

    /** PEANUTS(personal build fold13): the layer a shape gives, as the key of Pack.huds: its height for a shape taller than 16:9 (1280 x h), minus its width
     *  for a wider one (w x 720), 0 for 16:9 or none */
    static int layerKey(String shape) {
        int h = layerHeight(shape);
        if (h > 720) return h;
        if (h != 720) return 0;
        String[] c = shape.split(":");
        double a = Integer.parseInt(c[0].trim()) / (double) Integer.parseInt(c[1].trim());
        return -(int) (Math.round(1280.0 * a / K169 / 2.0) * 2);
    }

    /** Whether an aspect plan ("<build>,<kind>,m0x..,<word>[,<new word>]" rows, ';' between) has a row that makes the 2D layers taller for this main build:
     *  layout_height_bl, or (PEANUTS(personal build fold12)) page_ldp_half, page_ldp_h360, page_ldr_h360, page_ldr_tall or tall_f32_movz (aspect_plan.h) */
    static final java.util.Set<String> LAYER_KINDS = new java.util.HashSet<>(java.util.Arrays.asList("layout_height_bl", "page_ldp_half", "page_ldp_h360", "page_ldr_h360", "page_ldr_tall", "tall_f32_movz",
            "call_layer_h", "call_layer_w", "page_ldr_w640", "wide_f32_movz", "page_ldp_half_hw", "page_ldr_wide"));
    static boolean movesLayers(String plan, String mainBuild) {
        if (plan == null || mainBuild == null) return false;
        for (String row : plan.split(";")) {
            String[] f = row.split(",");
            if ((f.length == 4 || f.length == 5) && f[0].trim().equalsIgnoreCase(mainBuild) && LAYER_KINDS.contains(f[1].trim())) return true;
        }
        return false;
    }

    /** The overlay folder for a layer height: the pack's nearest hud_fill row within NEAR, null for none */
    static File overlay(Map<Integer, String> huds, File packDir, int layer) {
        if (huds == null || packDir == null || (layer <= 720 && layer >= 0)) return null;   // fold13: a negative key is a wider layer's width
        Integer best = null;
        for (Integer h : huds.keySet())
            if (Integer.signum(h) == Integer.signum(layer) && Math.abs(h - layer) <= NEAR && (best == null || Math.abs(h - layer) < Math.abs(best - layer))) best = h;
        if (best == null) return null;
        String rel = huds.get(best);
        if (rel == null || rel.isEmpty() || rel.startsWith("/") || rel.contains("..")) return null;
        File d = new File(packDir, rel);
        return d.isDirectory() ? d : null;
    }

    /** The last value of a key among env lines ("K=V"), null without one */
    static String last(List<String> env, String key) {
        String v = null;
        for (String kv : env) if (kv.startsWith(key + "=")) v = kv.substring(key.length() + 1);
        return v;
    }

    /** The DM_ROMFS_OVERLAY line with the overlay added last, the log note in note[0]; null (and a note when it says why) when nothing is added */
    static String envLine(List<String> env, Map<Integer, String> huds, File packDir, String fillShape, String plan, String mainBuild, String[] note) {
        return envLine(env, huds, packDir, fillShape, plan, mainBuild, note, false);
    }

    /** selfLayers (PEANUTS(personal build fold13)): the overlay itself makes the game draw at the layer's shape (The Witcher 3's rendering.ini, a cam_matrix row marked
     *  native): no aspect_plan row has to make the 2D layers taller */
    static String envLine(List<String> env, Map<Integer, String> huds, File packDir, String fillShape, String plan, String mainBuild, String[] note, boolean selfLayers) {
        if (fillShape == null) return null;
        int layer = layerKey(fillShape);   // fold13: a wider screen has its overlays too
        if (layer == 0) return null;
        if (huds == null || huds.isEmpty()) {
            if (selfLayers || movesLayers(plan, mainBuild)) note[0] = "[nxlaunch] HUD fill: the pack has no hud_fill overlay (made before HUD fill): Prepare again, or the HUD stays at the centre";
            return null;
        }
        if (!selfLayers && !movesLayers(plan, mainBuild)) { note[0] = "[nxlaunch] HUD fill: the aspect plan in force has no row that makes the 2D layers taller for this build (a DM_ASPECT_PLAN line of yours?): the HUD stays at the centre"; return null; }
        File d = overlay(huds, packDir, layer);
        if (d == null) { note[0] = String.format(Locale.ROOT, "[nxlaunch] HUD fill: no overlay within %d of the %s layer (Prepare again, on this screen?)", NEAR, layer > 0 ? "1280x" + layer : -layer + "x720"); return null; }
        String chain = last(env, ENV);
        note[0] = "[nxlaunch] HUD fill: " + d.getName() + " overlay for the " + (layer > 0 ? "1280x" + layer : -layer + "x720") + " layer";
        return ENV + "=" + (chain != null && !chain.isEmpty() ? chain + ":" : "") + d.getPath();
    }

    /** PEANUTS(personal build fold13): the screen shapes this device has shown (landscape "w:h", 16:9 left out), kept in &lt;files&gt;/hud_shapes.txt for Prepare
     *  (scripts/pack_android.py hud_overlays makes an overlay for each): a foldable's two screens once each has been seen. At most 8 lines, the newest kept */
    static final String SHAPES = "hud_shapes.txt";
    static void noteShape(File filesDir, int widthPx, int heightPx) { noteShape(filesDir, widthPx, heightPx, false); }
    /** asShown (a game window whose orientation is free): an upright screen is kept upright, so an unfolded Fold held upright gets its own (taller) HUD */
    static void noteShape(File filesDir, int widthPx, int heightPx, boolean asShown) {
        if (filesDir == null || widthPx <= 0 || heightPx <= 0) return;
        int w = asShown ? widthPx : Math.max(widthPx, heightPx), h = asShown ? heightPx : Math.min(widthPx, heightPx);
        // fold13u (review): the shape a start uses (ScreenShape.ratio: near 16:9 none, below 0.8 4:5, above 3.99 399:100), so Prepare makes the overlay the start looks for
        String shape = ScreenShape.ratio(w, h, false);
        if (shape == null) return;
        File f = new File(filesDir, SHAPES);
        List<String> lines = new java.util.ArrayList<>();
        try { if (f.isFile()) for (String l : java.nio.file.Files.readAllLines(f.toPath())) if (!l.trim().isEmpty() && !l.startsWith("#") && !l.trim().equals(shape)) lines.add(l.trim()); }
        catch (java.io.IOException e) { return; }
        if (lines.size() >= 8) lines = new java.util.ArrayList<>(lines.subList(lines.size() - 7, lines.size()));
        lines.add(shape);
        try { java.nio.file.Files.write(f.toPath(), ("# the screen shapes this device has shown (HudFill.noteShape): Prepare makes a HUD overlay for each\n" + String.join("\n", lines) + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8)); }
        catch (java.io.IOException ignored) { /* the next screen tries again */ }
    }

    /** PEANUTS(personal build fold13): the shapes noteShape kept (oldest first), empty without the file */
    static List<String> shapes(File filesDir) {
        List<String> out = new java.util.ArrayList<>();
        File f = filesDir == null ? null : new File(filesDir, SHAPES);
        if (f == null || !f.isFile()) return out;
        try { for (String l : java.nio.file.Files.readAllLines(f.toPath())) if (!l.trim().isEmpty() && !l.startsWith("#")) out.add(l.trim()); }
        catch (java.io.IOException e) { /* none */ }
        return out;
    }

    /** PEANUTS(personal build fold11): whether game.tsv has a row of that key */
    static boolean hasRow(byte[] gameTsv, String key) {
        if (gameTsv == null) return false;
        for (String row : new String(gameTsv, java.nio.charset.StandardCharsets.UTF_8).split("\n")) if (row.split("\t", 2)[0].trim().equals(key)) return true;
        return false;
    }
}
