package dev.peanuts;

import java.util.List;

/** PERSONAL BUILD ONLY (PeanutsDev-fold2, not for upstream): the PRs keep their own defaults (bug fixes on, the rest off, no probes);
 *  this only adds BOTW's graphics fix and starts the companion on this screen. Drop this file and its call sites to get the PRs alone. */
public final class FoldBuild {
    private FoldBuild() {}

    /** Settings › Screens › Companion screen when never chosen: "free" (This screen) instead of the PR's "physical" */
    public static final String COMPANION_SCREEN = "free";

    /** BOTW's graphics fix on Adreno with Turnip (red/blue shadows, white water); the system driver ignores it */
    private static final String BOTW = "01007EF00011E000";

    /** Before the user's lines (GameActivity: the last line wins), only when no line sets the key */
    public static void defaults(List<String> env, List<String> user, String titleId) {
        if (BOTW.equalsIgnoreCase(titleId)) add(env, user, "IR3_SHADER_DEBUG=nouboopt");
    }

    private static void add(List<String> env, List<String> user, String kv) {
        String k = kv.substring(0, kv.indexOf('=') + 1);
        for (String l : env) if (l.startsWith(k)) return;
        for (String l : user) if (l.startsWith(k)) return;
        env.add(kv);
    }
}
