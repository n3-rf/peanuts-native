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

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (saved != null) { finish(); return; }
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
                dev.peanuts.Screens.startGame(this, play);
                finish();
            });
        }, "nx-restart").start();
    }
}
