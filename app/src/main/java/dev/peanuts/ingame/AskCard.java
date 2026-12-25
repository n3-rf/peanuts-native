package dev.peanuts.ingame;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * (fold21) A question over the paused game in the in-game menus' look (Look): a card in the middle of the screen on the scrim, the
 * panel's grey sheet with a hairline, the solid icon on a peanut-brown disc, the panel's text colours, two rounded buttons (the safe one in the row grey, the
 * other in banana yellow), the controller's yellow ring. Touch, D-pad / stick left-right, A to choose, B for the safe choice. It cannot be dismissed otherwise.
 * In place of the Android AlertDialog the screen-change question used (GameActivity.askRestart).
 */
public final class AskCard {
    private AskCard() {}

    /** Shows the question; `keys`: the controller's confirm and back keycodes (the game's Switch A and B, PadPanel.confirmBack; null: BUTTON_A, BUTTON_B).
     * `safe` runs on its button and on back, `go` on the other. The dialog returned is dismissed by either, or by its caller */
    public static Dialog show(Activity a, int[] keys, String icon, CharSequence title, CharSequence message, String safeLabel, Runnable safe, String goLabel, Runnable go) {
        Dialog d = new Dialog(a);
        d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        d.setCancelable(false);
        d.setCanceledOnTouchOutside(false);

        FrameLayout root = new FrameLayout(a);
        root.setBackgroundColor(Look.SCRIM);
        root.setClickable(true);   // a touch beside the card does nothing (the question stays)

        LinearLayout card = new LinearLayout(a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        GradientDrawable bg = Look.round(Look.SHEET, Look.dp(a, 20));
        bg.setStroke(Math.max(1, Look.dp(a, 1)), Look.HAIRLINE);
        card.setBackground(bg);
        card.setElevation(Look.dp(a, 16));
        int pad = Look.dp(a, 22);
        card.setPadding(pad, Look.dp(a, 24), pad, Look.dp(a, 18));
        card.setClickable(true);

        // The icon on a peanut-brown disc, as the rail's selected tab
        // (none on a screen under 380 dp tall, so the card fits: a phone's outer screen held sideways)
        boolean low = a.getResources().getDisplayMetrics().heightPixels < Look.dp(a, 380);
        Drawable ic = low ? null : Look.icon(a, icon, Look.Ink.SELECTED);
        if (ic != null) {
            ImageView iv = new ImageView(a);
            iv.setImageDrawable(ic);
            iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
            GradientDrawable disc = new GradientDrawable();
            disc.setShape(GradientDrawable.OVAL);
            disc.setColor(Look.PEANUT);
            iv.setBackground(disc);
            int ip = Look.dp(a, 13);
            iv.setPadding(ip, ip, ip, ip);
            int s = Look.dp(a, 56);
            LinearLayout.LayoutParams il = new LinearLayout.LayoutParams(s, s);
            il.bottomMargin = Look.dp(a, 14);
            card.addView(iv, il);
        }
        TextView t = label(a, 19, Look.TEXT, true);
        t.setText(title);
        t.setGravity(Gravity.CENTER);
        card.addView(t, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        TextView m = label(a, 14, Look.QUIET, false);
        m.setText(message);
        m.setGravity(Gravity.CENTER);
        m.setLineSpacing(Look.dp(a, 3), 1f);
        LinearLayout.LayoutParams ml = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ml.topMargin = Look.dp(a, 8);
        ml.bottomMargin = Look.dp(a, 20);
        card.addView(m, ml);

        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.HORIZONTAL);
        TextView[] b = new TextView[2];
        boolean[] done = {false};
        int[] sel = {0, 0};   // the controller's choice (0 the safe one), and whether a controller is in use (the ring shows then only)
        Runnable[] runs = {safe, go};
        for (int i = 0; i < 2; i++) {
            int k = i;
            TextView x = label(a, 15, i == 0 ? Look.TEXT : Look.ON_YELLOW, i == 1);
            if (i == 0) x.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
            x.setText(i == 0 ? safeLabel : goLabel);
            x.setGravity(Gravity.CENTER);
            x.setSingleLine(true);
            x.setPadding(Look.dp(a, 12), 0, Look.dp(a, 12), 0);
            x.setClickable(true);
            x.setOnClickListener(v -> { if (done[0]) return; done[0] = true; d.dismiss(); if (runs[k] != null) runs[k].run(); });
            LinearLayout.LayoutParams bl = new LinearLayout.LayoutParams(0, Look.dp(a, 48), 1);
            if (i == 1) bl.leftMargin = Look.dp(a, 10);
            row.addView(x, bl);
            b[i] = x;
        }
        paint(a, b, sel);
        card.addView(row, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // The card in the middle: at most 420 dp wide, 16 dp from the edges on a narrow screen
        int wpx = a.getResources().getDisplayMetrics().widthPixels;
        int cw = Math.min(Look.dp(a, 420), wpx - 2 * Look.dp(a, 16));
        FrameLayout.LayoutParams cl = new FrameLayout.LayoutParams(cw, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        root.addView(card, cl);
        root.addOnLayoutChangeListener((v, l, t2, r, bt, ol, ot, or, ob) -> {   // a fold or a turn while it is up: the width follows the new screen
            int nw = Math.min(Look.dp(a, 420), (r - l) - 2 * Look.dp(a, 16));
            if (nw > 0 && nw != cl.width) { cl.width = nw; card.post(() -> card.setLayoutParams(cl)); }
        });
        d.setContentView(root);

        // The controller: left / right between the two, A (or Enter / the D-pad's centre) chooses, B is the safe choice
        d.setOnKeyListener((dd, code, ev) -> {
            if (code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) return false;
            if (ev.getAction() != KeyEvent.ACTION_DOWN || ev.getRepeatCount() > 0) return true;   // a held button (the A that picked Fill in the panel) chooses nothing
            boolean first = sel[1] == 0;
            sel[1] = 1;
            int ok = keys != null && keys.length > 1 ? keys[0] : KeyEvent.KEYCODE_BUTTON_A, no = keys != null && keys.length > 1 ? keys[1] : KeyEvent.KEYCODE_BUTTON_B;
            if (code == ok) code = KeyEvent.KEYCODE_ENTER;   // the game's A, as the in-game menus take it
            else if (code == no) code = KeyEvent.KEYCODE_ESCAPE;   // the game's B
            else if (code == KeyEvent.KEYCODE_BUTTON_A || code == KeyEvent.KEYCODE_BUTTON_B) return true;   // the other face buttons do nothing
            switch (code) {
                case KeyEvent.KEYCODE_DPAD_LEFT: sel[0] = 0; paint(a, b, sel); return true;
                case KeyEvent.KEYCODE_DPAD_RIGHT: sel[0] = 1; paint(a, b, sel); return true;
                case KeyEvent.KEYCODE_DPAD_CENTER: case KeyEvent.KEYCODE_ENTER:
                    if (first) { paint(a, b, sel); return true; }   // the first press shows the ring on the safe choice, as the menus do
                    b[sel[0]].performClick(); return true;
                case KeyEvent.KEYCODE_BACK: case KeyEvent.KEYCODE_ESCAPE:
                    b[0].performClick(); return true;
                default: return true;   // nothing else reaches the paused game
            }
        });

        Window w = d.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
            w.setDecorFitsSystemWindows(false);
            // shown without taking the focus first, so the game's immersive mode stays (no system bars flash in), then focusable for the controller
            w.setFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);   // as Pop's: without the focus only until it shows (it takes no text, so no keyboard goes over it)
        }
        d.setOnShowListener(x -> {
            if (w == null) return;
            android.view.WindowInsetsController ic2 = w.getInsetsController();
            if (ic2 != null) {
                ic2.hide(WindowInsets.Type.systemBars());
                ic2.setSystemBarsBehavior(android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
            w.setFlags(0, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);   // focusable now, for the controller
            card.setAlpha(0f);
            card.setScaleX(0.96f);
            card.setScaleY(0.96f);
            card.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(Look.OPEN_MS).setInterpolator(Look.OUT).start();
            root.setAlpha(0f);
            root.animate().alpha(1f).setDuration(Look.OPEN_MS).setInterpolator(Look.OUT).start();
        });
        d.show();
        return d;
    }

    private static TextView label(Context c, float sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        t.setIncludeFontPadding(false);
        return t;
    }

    /** The two buttons: the safe one in the row grey, the other in banana yellow; with a controller, the chosen one gets the ring (yellow, light on the yellow) */
    private static void paint(Context c, TextView[] b, int[] sel) {
        for (int i = 0; i < 2; i++) {
            GradientDrawable g = Look.round(i == 0 ? Look.ROW : Look.YELLOW, Look.dp(c, 14));
            if (sel[1] == 1 && sel[0] == i) g.setStroke(Math.round(3f * c.getResources().getDisplayMetrics().density), i == 0 ? Look.YELLOW : Look.TEXT);   // yellow on the grey one, the panel's light text colour on the yellow one
            b[i].setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x33FFFFFF), g, null));
        }
    }
}
