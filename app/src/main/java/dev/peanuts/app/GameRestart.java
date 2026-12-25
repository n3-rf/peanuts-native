package dev.peanuts.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.widget.FrameLayout;
import android.widget.TextView;

import java.io.File;
import java.io.FileWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/**
 * PEANUTS(personal build fold19): Restart the game for the new screen shape (GameActivity.shapeWatch). Runs in the launcher's process: it waits for the game's
 * process to end (one host per process: a new screen in the old process would find the host taken), then starts the game again with the same extras. Not
 * exported: only GameActivity starts it.
 *
 * fold27 (owner 2026-12-03: Restart only closed the game). The old screen was translucent, noHistory and had no configChanges: when the game's task went, the
 * display took the device's own orientation back, Android recreated it, the old instance's wait saw it destroyed and the new one finished on its saved state, so
 * nothing started. Now it is an opaque "Restarting" screen that keeps itself through a turn or a fold (configChanges, no noHistory), a recreated one waits and
 * starts the game too, the start waits until the screen is resumed (a start from the background is dropped by Android without an error), and the wait ends when
 * ActivityManager no longer lists the old process either. Each step goes to logs/restart.log (shared with the other logs).
 */
public final class GameRestart extends Activity {
    private static final String TAG = "nxrestart";
    private Intent play;
    private boolean ready, resumed, started;   // ready: the old process is gone, the start waits for onResume

    static void start(GameActivity g) {
        Intent play = new Intent(g, GameActivity.class).putExtras(g.getIntent());
        play.removeExtra("pn_lift_at"); play.removeExtra("pn_lift_from"); play.removeExtra("pn_lift_screen");   // the cover lift's extras (dev.peanuts.ui): no lift from Home's tile
        play.removeExtra("peanuts_tv");   // Screens.TV: Screens.startGame decides the TV again, as Home's Play does
        // on the built-in screen, as Home: Screens.startGame picks the game's screen (TV, Swap screens) from the launcher's own display, and on the TV it would skip
        // the TV branch (a game moved to a TV mid-run came back without its TV setup, or on Screen 2 with Swap screens)
        g.startActivity(new Intent(g, GameRestart.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra("restart_pid", android.os.Process.myPid()).putExtra("restart_game", play),
                android.app.ActivityOptions.makeBasic().setLaunchDisplayId(android.view.Display.DEFAULT_DISPLAY).toBundle());
    }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        play = getIntent().getParcelableExtra("restart_game");
        int pid = getIntent().getIntExtra("restart_pid", 0);
        if (play == null || play.getComponent() == null || !GameActivity.class.getName().equals(play.getComponent().getClassName())) { note("no game to start"); finish(); return; }
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        TextView t = new TextView(this);
        t.setText("Restarting the game…");
        t.setTextColor(0xCCFFFFFF);
        t.setTextSize(16);
        root.addView(t, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        setContentView(root);
        note(saved == null ? "asked for " + play.getStringExtra("title_id") + ", waiting for the game's process " + pid + " to end" : "screen recreated: waiting again");
        new Thread(() -> {
            long t0 = android.os.SystemClock.uptimeMillis();
            for (int i = 0; alive(pid) && i < 300; i++) {   // at most 30 s
                try { Thread.sleep(100); } catch (InterruptedException e) { return; }
            }
            if (alive(pid)) {   // the old game still runs: end it (the same app, so allowed)
                note("the game's process " + pid + " did not end in 30 s: ending it");
                android.os.Process.killProcess(pid);
                for (int k = 0; alive(pid) && k < 50; k++) {
                    try { Thread.sleep(100); } catch (InterruptedException e) { return; }
                }
            }
            boolean gone = !alive(pid);
            note("the game's process " + (gone ? "ended" : "is still there") + " after " + (android.os.SystemClock.uptimeMillis() - t0) + " ms");
            try { Thread.sleep(250); } catch (InterruptedException e) { return; }   // Android's own clean-up of the old process (its task, its services) settles first
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) { note("the restart screen was closed before the start"); return; }
                if (!gone) {   // a new start would land in the old process (one host per process)
                    note("not started: the old process is still there");
                    android.widget.Toast.makeText(this, "The game did not close in time: start it again from the list", android.widget.Toast.LENGTH_LONG).show();
                    finish(); return;
                }
                ready = true;
                if (resumed) startNow();
                else {   // left (Home, another app) during the wait: it is out of Recents, so it would linger out of reach; give up after 10 s
                    note("waiting for the restart screen to be in front");
                    giveUpLater();
                }
            });
        }, "nx-restart").start();
    }

    @Override protected void onResume() { super.onResume(); resumed = true; if (ready && !started && !isFinishing()) startNow(); }
    @Override protected void onPause() { resumed = false; super.onPause(); }

    /** 10 s after the old process ended without this screen in front: give up, unless Android is asleep (the Thor's lid closed while both panels play on, GameHold):
     * a sleeping display resumes nothing, so it waits for the wake-up's onResume instead */
    private void giveUpLater() {
        getWindow().getDecorView().postDelayed(() -> {
            if (started || isFinishing() || isDestroyed()) return;
            android.os.PowerManager pm = getSystemService(android.os.PowerManager.class);
            if (pm != null && !pm.isInteractive()) { note("Android is asleep: waiting for the screen to be in front"); giveUpLater(); return; }
            note("not started: the restart screen was not in front within 10 s");
            android.widget.Toast.makeText(this, "The game did not start again: start it from the list", android.widget.Toast.LENGTH_LONG).show();
            finish();
        }, 10_000);
    }

    private void startNow() {
        started = true;
        play.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            dev.peanuts.screens.Screens.startGame(this, play);
            note("start asked");
        } catch (RuntimeException e) {
            note("the start failed: " + e);
            android.widget.Toast.makeText(this, "The game could not start again: start it from the list", android.widget.Toast.LENGTH_LONG).show();
        }
        finish();
    }

    @Override protected void onDestroy() {
        if (!started && !isChangingConfigurations()) note("restart screen closed before the start");
        super.onDestroy();
    }

    /** The old game's process is still there: /proc has it as this app's :game (not a pid reused by another process), or ActivityManager still lists it */
    private boolean alive(int pid) {
        if (pid <= 0) return false;
        try {
            String cmd = new String(Files.readAllBytes(new File("/proc/" + pid + "/cmdline").toPath()), StandardCharsets.UTF_8);
            if (cmd.startsWith(getPackageName() + ":game")) return true;
        } catch (Exception ignored) {
            // gone, or not readable: ActivityManager's list decides
        }
        return dev.peanuts.GameReturn.processAlive(this, ":game", pid);
    }

    /** One step of the restart: logcat, and logs/restart.log (the last restart's steps; Share log lists it with the game's logs) */
    private void note(String what) {
        Log.i(TAG, what);
        try {
            File ext = getExternalFilesDir(null);
            if (ext == null) return;
            File dir = new File(ext, "logs");
            if (!dir.isDirectory() && !dir.mkdirs()) return;
            File f = new File(dir, "restart.log");
            boolean fresh = what.startsWith("asked for") || f.length() > 64 * 1024;   // a new restart starts the file again
            try (FileWriter w = new FileWriter(f, !fresh)) {
                w.write(new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS", java.util.Locale.ROOT).format(new java.util.Date()) + "  " + what + "\n");
            }
        } catch (Exception e) {
            Log.w(TAG, "restart.log: " + e);
        }
    }
}
