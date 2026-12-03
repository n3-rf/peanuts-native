package dev.nxnative.android;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * PEANUTS(personal build fold19): Restart the game for the new screen shape (GameActivity.shapeWatch). Runs in the launcher's process, draws nothing: it waits
 * for the game's process to end (one host per process: a new screen in the old process would find the host taken), then starts the game again with the same
 * extras. Not exported: only GameActivity starts it.
 */
public final class GameRestart extends Activity {
    static void start(GameActivity g) {
        Intent play = new Intent(g, GameActivity.class).putExtras(g.getIntent());
        g.startActivity(new Intent(g, GameRestart.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra("restart_pid", android.os.Process.myPid()).putExtra("restart_game", play));
    }

    private boolean handed;   // the game was started again: a screen recreated after that has nothing left to do

    // A restart asked after a turn or a fold: when the game's screen (locked to landscape) goes, the display turns back, and a screen recreated by that change
    // used to finish at once, so the game ended and never started again. configChanges keeps this screen through the change (manifest); if Android recreates it
    // anyway, the new one waits and starts the game, unless the old one had already done it
    @Override protected void onSaveInstanceState(Bundle out) { super.onSaveInstanceState(out); out.putBoolean("handed", handed); }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (saved != null && saved.getBoolean("handed")) { finish(); return; }
        Intent play = getIntent().getParcelableExtra("restart_game");
        int pid = getIntent().getIntExtra("restart_pid", 0);
        if (play == null || play.getComponent() == null || !GameActivity.class.getName().equals(play.getComponent().getClassName())) { finish(); return; }
        new Thread(() -> {
            java.io.File proc = new java.io.File("/proc/" + pid);
            for (int i = 0; pid > 0 && proc.exists() && i < 300; i++) {   // at most 30 s
                try { Thread.sleep(100); } catch (InterruptedException e) { return; }
            }
            boolean gone = pid <= 0 || !proc.exists();
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (!gone) {   // the old game still runs: a new start would land in its process (one host per process)
                    android.widget.Toast.makeText(this, "The game did not close in time: start it again from the list", android.widget.Toast.LENGTH_LONG).show();
                    finish(); return;
                }
                play.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                handed = true;
                android.util.Log.i("nxlaunch", "restart: the old game's process ended, the game starts again");
                dev.peanuts.Screens.startGame(this, play);
                finish();
            });
        }, "nx-restart").start();
    }
}
