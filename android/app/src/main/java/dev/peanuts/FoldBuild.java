package dev.peanuts;

import java.util.List;

/** PERSONAL BUILD ONLY (PeanutsDev-fold1, not for upstream): every switch of the 0.1.8 series on by default, for playing on a foldable.
 *  A default only: a line the launcher, Advanced, the game's env file or env.txt already sets wins (it is never added then), and the
 *  host still reads its own defaults for anything not listed. Drop this file and its three call sites to get the PRs' own defaults back. */
public final class FoldBuild {
    private FoldBuild() {}

    /** Settings › Screens › Free space starts On (PeanutsPrefs.freeSpace); the companion's place keeps its own default, Auto */
    public static final boolean FREE_SPACE = true;

    /** On every game. DM_VK_FG_LEAD_US is left unset so the grid's margin is the measured GPU time, the floor DM_VK_FG_LEAD_AUTO learns above.
     *  None of these exclude another: FG_PHASE stays off on FG_GRID_FRAC's unrounded chain by itself, and with FG_LEAD_AUTO it does not count a drop twice. */
    private static final String[] ENV = {
            "DM_VK_FG_GRID=1",          // frame generation on the panel's grid
            "DM_VK_FG_LEAD_AUTO=1",     // margin learnt from the display's reports
            "DM_VK_FG_GRID_FRAC=1",     // grid for x3 and uneven holds
            "DM_VK_FG_PHASE=1",         // frame limiter's phase held against the grid
            "DM_VK_FG_REPHASE=1",       // a panel phase move keeps the grid
            "DM_VK_PRESENT_GRID=1",     // the game's own frames on the grid (already the host's default)
            "DM_VK_REFRESH_FOLD=1",     // 240 Hz vsync folded to the panel's rate (already the default)
            "DM_VK_FRAME_RATE=1",       // the window's frame rate vote (already the default)
            "DM_VK_ADPF=1",             // ADPF session (already the default)
            "DM_VK_ADPF_PIPELINE=1",    // as part of the graphics pipeline (already the default)
            "DM_VK_ADPF_BUSY=1",        // a plain session when Android answers EBUSY (already the default)
            "DM_TOUCH_UNBUFFERED=1",    // touch stick unbuffered
            "DM_PAD_UNBUFFERED_KEEP=1", // gamepad sticks stay unbuffered after a focus change (already the default)
    };

    /** BOTW's graphics fix on Adreno with Turnip (red/blue shadows, white water); the system driver ignores it */
    private static final String BOTW = "01007EF00011E000";

    /** Adds the defaults before the user's lines (GameActivity: the last line wins), each only when no line sets its key */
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
