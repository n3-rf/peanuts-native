package dev.nxnative.android;

import java.io.File;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * PEANUTS(personal build fold11): HudFill on the JVM: the layer height of a shape (aspect_plan.h asp_layout_height), the plan check, the overlay picked within
 * NEAR and the DM_ROMFS_OVERLAY line with it last. Run by dm/tools/tests/test_android_hud_fill.py with {@code <work folder>}. Prints "ok <n>" and exits 0, or the
 * first failure and exits 1.
 */
public final class HudFillJvmTest {
    private static int n;

    static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
        n++;
    }

    public static void main(String[] a) throws Exception {
        try {
            run(new File(a[0]));
        } catch (AssertionError e) {
            System.out.println("FAIL: " + e.getMessage());
            System.exit(1);
        }
        System.out.println("ok " + n);
    }

    static void run(File work) throws Exception {
        check(HudFill.layerHeight("10:9") == 1152, "10:9 is a 1152 layer");
        check(HudFill.layerHeight("2176:1968") == 1158, "the Fold's inner screen: " + HudFill.layerHeight("2176:1968"));
        check(HudFill.layerHeight("21:9") == 720 && HudFill.layerHeight("16:9") == 0 && HudFill.layerHeight(null) == 0 && HudFill.layerHeight("x") == 0, "wide, 16:9, none");
        String smo = "b424be150a8e7d78701cbe7a439d9ebf", other = "cccccccccccccccccccccccccccccccc";
        String plan = smo + ",ratio_fmov,m0x74d2ec,0018211e;" + smo + ",layout_height_bl,m0x6330e4,33700494";
        String ratioOnly = smo + ",ratio_fmov,m0x74d2ec,0018211e";
        check(HudFill.movesLayers(plan, smo) && !HudFill.movesLayers(ratioOnly, smo) && !HudFill.movesLayers(plan, other), "the plan's layer rows");
        // PEANUTS(personal build fold12): Breath of the Wild 1.9.0's page_ldp_half and Mario Kart 8 Deluxe 4.0.1's tall_f32_movz make the layers taller too
        String botw = "cd57b23fa4bbad65803d9788c01821ee", mk8 = "158c0c7399aabd7bf83795c2ef3484c7";
        check(HudFill.movesLayers(botw + ",ratio_fmov,m0x10edb0c,0018211e;" + botw + ",page_ldp_half,m0xf72d68,00102c1e,2019402d", botw), "BOTW's 2D rows");
        check(HudFill.movesLayers(mk8 + ",tall_f32_movz,m0x3cebf8,8a76b852", mk8) && !HudFill.movesLayers(mk8 + ",word,m0x3cd224,0ad189b9,4311412d", mk8), "MK8's 2D rows, not its camera words");
        File pack = new File(work, "pack");
        Files.createDirectories(new File(pack, "hud_fill/1152").toPath());
        Map<Integer, String> huds = new LinkedHashMap<>();
        huds.put(1152, "hud_fill/1152");
        check(new File(pack, "hud_fill/1152").equals(HudFill.overlay(huds, pack, 1158)), "1158 takes the 1152 overlay");
        check(HudFill.overlay(huds, pack, 1300) == null && HudFill.overlay(huds, pack, 720) == null, "too far, or no taller layer");
        huds.put(1300, "../x");
        check(HudFill.overlay(huds, pack, 1300) == null, "a path out of the pack");
        huds.remove(1300);
        String ov = new File(pack, "hud_fill/1152").getPath();
        List<String> env = new ArrayList<>(List.of("DM_ROMFS=x", "DM_ROMFS_OVERLAY=/mods/a"));
        String[] note = {null};
        String line = HudFill.envLine(env, huds, pack, "2176:1968", plan, smo, note);
        check(("DM_ROMFS_OVERLAY=/mods/a:" + ov).equals(line), "the overlay last: " + line);
        check(note[0] != null && note[0].contains("1152"), "the log note");
        note[0] = null;
        check(("DM_ROMFS_OVERLAY=" + ov).equals(HudFill.envLine(new ArrayList<>(), huds, pack, "2176:1968", plan, smo, note)), "alone");
        note[0] = null;
        check(HudFill.envLine(env, huds, pack, "2176:1968", ratioOnly, smo, note) == null && note[0] != null, "a plan without layer rows: nothing, and why");
        note[0] = null;
        check(HudFill.envLine(env, huds, pack, null, plan, smo, note) == null && note[0] == null, "no Fill: nothing");
        check(HudFill.envLine(env, huds, pack, "21:9", plan, smo, note) == null && note[0] != null, "a wide screen without its overlay: nothing, and why");
        // PEANUTS(personal build fold13): a wider screen's layer (-W) and its overlay
        check(HudFill.layerKey("20:9") == -1600 && HudFill.layerKey("10:9") == 1152 && HudFill.layerKey("16:9") == 0, "layer keys");
        Files.createDirectories(new File(pack, "hud_fill/1600x720").toPath());
        huds.put(-1600, "hud_fill/1600x720");
        check(new File(pack, "hud_fill/1600x720").equals(HudFill.overlay(huds, pack, -1590)) && HudFill.overlay(huds, pack, 1600) == null, "a wider overlay, never for a taller layer");
        huds.remove(-1600);
        check(HudFill.envLine(env, new LinkedHashMap<>(), pack, "2176:1968", plan, smo, note) == null && note[0] != null && note[0].contains("Prepare again"), "a pack from before HUD fill: nothing, and Prepare again");
        note[0] = null;
        check(HudFill.hasRow("a\t1\nhud_fill\t1152\n".getBytes(java.nio.charset.StandardCharsets.UTF_8), "hud_fill")
                && !HudFill.hasRow("hud_fillx\t1\n".getBytes(java.nio.charset.StandardCharsets.UTF_8), "hud_fill") && !HudFill.hasRow(null, "hud_fill"), "game.tsv rows");
        check("3".equals(HudFill.last(List.of("A=1", "B=2", "A=3"), "A")) && HudFill.last(List.of(), "A") == null, "the last line wins");
    }
}
