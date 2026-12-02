package dev.peanuts;

import java.util.List;

/** PERSONAL BUILD ONLY (PeanutsDev-fold10, not for upstream): the frame generation improvements of this build on by default (diagnostic probes stay off),
 *  BOTW's graphics fix, the companion on this screen (Super Mario Odyssey's float16 limit is no longer set: that lead was ruled out). A default only: a line the launcher, Advanced, the game's env file
 *  or env.txt sets wins. Drop this file and its call sites to get the commits' own defaults back. */
public final class FoldBuild {
    private FoldBuild() {}

    /** Settings › Screens › Companion screen when never chosen: "free" (This screen) instead of the PR's "physical" */
    public static final String COMPANION_SCREEN = "free";

    /** BOTW's graphics fix on Adreno with Turnip (red/blue shadows, white water); the system driver ignores it */
    private static final String BOTW = "01007EF00011E000";

    /** On every game. DM_VK_FG_LEAD_US unset: the grid's margin is the measured GPU time, the floor DM_VK_FG_LEAD_AUTO learns above.
     *  None exclude another (FG_PHASE stays off on FG_GRID_FRAC's unrounded chain by itself; with FG_LEAD_AUTO a drop is not counted twice). */
    private static final String[] ENV = {
            "DM_VK_FG_GRID=1", "DM_VK_FG_LEAD_AUTO=1", "DM_VK_FG_GRID_FRAC=1", "DM_VK_FG_PHASE=1", "DM_VK_FG_REPHASE=1",
            "DM_SCREEN_RENDER=1",   // fold13y: the game renders at the screen's shape, at most 1280x720's pixels (dm/host/screen_render.h), so engine HUDs sit at its edges
            "DM_FILL_LIVE=1",   // fold13: Fill follows Fit / Fill and the screen's shape while the game runs (loader.c nxhost_aspect_set)
            "DM_FOV_LIVE=1",   // fold12: the in-game panel's Field of view for games with fov_plan rows (Super Mario Odyssey, Breath of the Wild 1.9.0, Mario Kart 8 Deluxe 4.0.1)
            // already the defaults, listed so the build says what it runs with
            "DM_VK_PRESENT_GRID=1", "DM_VK_REFRESH_FOLD=1", "DM_VK_FRAME_RATE=1", "DM_VK_ADPF=1", "DM_VK_ADPF_PIPELINE=1",
    };

    /** Before the user's lines (GameActivity: the last line wins), only when no line sets the key */
    public static void defaults(List<String> env, List<String> user, String titleId) {
        for (String kv : ENV) add(env, user, kv);
        if (BOTW.equalsIgnoreCase(titleId)) add(env, user, "IR3_SHADER_DEBUG=nouboopt");
    }

    private static void add(List<String> env, List<String> user, String kv) {
        String k = kv.substring(0, kv.indexOf('=') + 1);
        for (String l : env) if (l.startsWith(k)) return;
        for (String l : user) if (l.startsWith(k)) return;
        env.add(kv);
    }
}
