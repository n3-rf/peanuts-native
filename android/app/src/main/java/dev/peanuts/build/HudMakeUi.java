package dev.peanuts.build;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ComponentName;
import android.content.Context;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.RemoteException;
import android.util.Log;
import android.widget.LinearLayout;
import android.widget.ProgressBar;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.concurrent.atomic.AtomicBoolean;

import dev.peanuts.ui.PUi;

/**
 * PEANUTS(personal build fold13): the HUD at the screen's edges without Prepare. A start with Display › Fill whose pack has no HUD overlay for this screen's
 * layer (dev.nxnative.android.HudFill.layerKey), or one an earlier app or game version made, has it made first (PackService MSG_HUD: dm/tools/hud_fill.py on
 * the game's own files, a few seconds, about a minute for Breath of the Wild's 33 MB of layouts) behind the same short wait as the shader upgrade
 * (ShaderUpgradeUi); then the start goes on. Prepare still makes them too. Busy, failed or no answer: the start goes on with the HUD at the centre, one log line
 * says why. Kept in the pack (hud_fill/&lt;W&gt;x&lt;H&gt;/ and its pack.tsv row) with a stamp: this app's commit and the game version (STAMP)
 */
public final class HudMakeUi {
    private HudMakeUi() {}

    private static final String TAG = "peanuts";
    private static final long WAIT_MS = 240_000, POLL_MS = 500;
    private static boolean running;

    /** The stamp an overlay made here carries: the app's commit (its rules and profile rows) and the game version (its files) */
    public static String stamp(String version) { return dev.nxnative.android.BuildConfig.NX_COMMIT + " " + version; }

    /** Whether an overlay folder is of another app or game version. fold13f: a folder without a stamp (Prepare's) too: made by an older tool, it is
     *  made again here once, beside it (its own stamped folder, which the start then prefers: HudFill.overlay takes the nearest layer) */
    public static boolean stale(File overlay, String version) {
        File f = new File(overlay, ".hud_stamp");
        if (!f.isFile()) return true;
        try { return !new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8).trim().equals(stamp(version)); }
        catch (java.io.IOException e) { return true; }
    }

    /**
     * Makes the overlay of size ("WxH") for titleId's pack from its game files (gameDir, version), then runs then on the main thread, however it ended: true when
     * it was started, false when the packer cannot be asked or another HUD is being made (the caller goes on at once). Main thread
     */
    public static boolean make(Activity a, String titleId, File packDir, File gameDir, long version, String size, Runnable then) {
        if (running) { Log.i(TAG, "hud: " + titleId + ": another start while the HUD is being made: this size skipped"); return false; }   // false: the caller goes on (a chain of sizes still reaches its end)
        Context app = a.getApplicationContext();
        Handler ui = new Handler(Looper.getMainLooper());
        AtomicBoolean ended = new AtomicBoolean();
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        PUi.add(box, PUi.body(a, "Preparing the HUD for this screen…"), 0);
        PUi.add(box, PUi.small(a, "Once for this screen: the game's HUD moved to its edges. A few seconds, about a minute for big games."), 6);
        ProgressBar bar = PUi.progress(a);
        bar.setIndeterminate(true);
        PUi.add(box, bar, 14, PUi.fill());
        AlertDialog wait = PUi.sheet(a, "Preparing the HUD", box).setCancelable(false).create();
        ServiceConnection[] conn = new ServiceConnection[1];
        java.util.function.BiConsumer<Integer, String> end = (code, line) -> {
            if (!ended.compareAndSet(false, true)) return;
            running = false;
            ui.removeCallbacksAndMessages(null);
            try { wait.dismiss(); } catch (RuntimeException e) { /* its activity is gone */ }
            try { if (conn[0] != null) app.unbindService(conn[0]); } catch (RuntimeException e) { /* not bound */ }
            if (code == 0) Log.i(TAG, "hud: " + titleId + " " + size + ": " + line);
            else Log.w(TAG, "hud: " + titleId + " " + size + ": not made (" + line + "): the HUD stays at the centre this time");
            then.run();
        };
        Messenger reply = new Messenger(new Handler(Looper.getMainLooper(), m -> {
            if (m.what != 10) return false;   // PackService.MSG_HUD_DONE (10 since 0.1.10: 6-8 are upstream's mod shaders messages)
            Bundle d = m.getData();
            end.accept(d.getInt("code", 1), d.getString("line", ""));
            return true;
        }));
        conn[0] = new ServiceConnection() {
            @Override public void onServiceConnected(ComponentName n, IBinder b) {
                Message m = Message.obtain(null, 9);   // PackService.MSG_HUD
                Bundle d = new Bundle();
                d.putString("title", titleId);
                d.putString("pack", packDir.getPath());
                d.putString("dump", gameDir.getPath());
                d.putLong("version", version);
                d.putString("size", size);
                d.putString("stamp", stamp(String.valueOf(version)));
                m.setData(d);
                m.replyTo = reply;
                try { new Messenger(b).send(m); } catch (RemoteException e) { end.accept(2, "the packer could not be asked: " + e); }
            }
            @Override public void onServiceDisconnected(ComponentName n) { end.accept(1, "the packer's process ended"); }
        };
        boolean bound;
        try { bound = app.bindService(Upstream.packBind(app), conn[0], Context.BIND_AUTO_CREATE); }
        catch (ClassNotFoundException | RuntimeException e) { Log.w(TAG, "hud: " + e); bound = false; }
        if (!bound) {
            try { app.unbindService(conn[0]); } catch (RuntimeException e) { /* not bound */ }
            return false;
        }
        running = true;
        wait.show();
        ui.postDelayed(() -> end.accept(2, "no answer within " + WAIT_MS / 1000 + " s"), WAIT_MS);
        return true;
    }
}
