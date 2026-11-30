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

    /** Whether an aspect plan ("<build>,<kind>,m0x..,<word>[,<new word>]" rows, ';' between) has a row that makes the 2D layers taller for this main build:
     *  layout_height_bl, or (PEANUTS(personal build fold12)) page_ldp_half, page_ldp_h360, page_ldr_h360, page_ldr_tall or tall_f32_movz (aspect_plan.h) */
    static final java.util.Set<String> LAYER_KINDS = new java.util.HashSet<>(java.util.Arrays.asList("layout_height_bl", "page_ldp_half", "page_ldp_h360", "page_ldr_h360", "page_ldr_tall", "tall_f32_movz"));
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
        if (huds == null || packDir == null || layer <= 720) return null;
        Integer best = null;
        for (Integer h : huds.keySet())
            if (Math.abs(h - layer) <= NEAR && (best == null || Math.abs(h - layer) < Math.abs(best - layer))) best = h;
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
        if (fillShape == null) return null;
        int layer = layerHeight(fillShape);
        if (layer <= 720) return null;
        if (huds == null || huds.isEmpty()) {
            if (movesLayers(plan, mainBuild)) note[0] = "[nxlaunch] HUD fill: the pack has no hud_fill overlay (made before HUD fill): Prepare again, or the HUD stays at the centre";
            return null;
        }
        if (!movesLayers(plan, mainBuild)) { note[0] = "[nxlaunch] HUD fill: the aspect plan in force has no row that makes the 2D layers taller for this build (a DM_ASPECT_PLAN line of yours?): the HUD stays at the centre"; return null; }
        File d = overlay(huds, packDir, layer);
        if (d == null) { note[0] = String.format(Locale.ROOT, "[nxlaunch] HUD fill: no overlay within %d of the %d layer (Prepare again?)", NEAR, layer); return null; }
        String chain = last(env, ENV);
        note[0] = "[nxlaunch] HUD fill: " + d.getName() + " overlay for the " + layer + " layer";
        return ENV + "=" + (chain != null && !chain.isEmpty() ? chain + ":" : "") + d.getPath();
    }

    /** PEANUTS(personal build fold11): whether game.tsv has a row of that key */
    static boolean hasRow(byte[] gameTsv, String key) {
        if (gameTsv == null) return false;
        for (String row : new String(gameTsv, java.nio.charset.StandardCharsets.UTF_8).split("\n")) if (row.split("\t", 2)[0].trim().equals(key)) return true;
        return false;
    }
}
