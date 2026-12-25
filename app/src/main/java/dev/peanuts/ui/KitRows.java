package dev.peanuts.ui;

import android.app.Activity;
import android.content.Context;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;
import java.util.Map;

import dev.peanuts.settings.CompanionSection;

/**
 * A game's build kit and its companion on the game's own page: a {@link KitRow} for each, the same as on Settings' two pages, and under an installed companion
 * the switch that shows it. What they say is read off the main thread, and again after a change.
 */
public final class KitRows {
    private final Activity a;
    private final String titleId, name, prefId;   // prefId: the title ID as the caller gave it, the key of its Show the companion (CompanionSection.secondScreen)
    private final Runnable changed;
    private final KitRow kit, companion;
    private final PUi.Setting show;
    private KitShelf.Item last;

    /** changed: the game's kit is another one now (the page says whether the game needs a build), null for a page without the kit's row */
    KitRows(Activity a, LinearLayout list, String titleId, String name, boolean withKit, Runnable changed) {
        this.a = a;
        this.titleId = titleId.toUpperCase(java.util.Locale.ROOT);
        this.name = name;
        this.prefId = titleId;
        this.changed = changed;
        kit = withKit ? new KitRow(a, waiting(false), true, this::load) : null;
        companion = new KitRow(a, waiting(true), true, this::load);
        if (kit != null) list.addView(kit, PUi.fill());
        list.addView(companion, PUi.fill());
        // where the companion shows: On (a second screen, a TV, beside the game or the in-game menu), This screen around the game's picture (dev.peanuts.FreeSpace),
        // or Off; not chosen, Settings › Screens › Companion screen decides (CompanionSection.secondScreen)
        show = new PUi.Setting(a, "", "Show the companion", v -> new Sheet(a).setTitle("Show the companion")
                .setSingleChoiceItems(new String[] {"On (a second screen, a TV or beside the game)", "This screen, around the game", "Off"}, showIndex(), (d, w) -> {
                    Feel.picked(d);
                    CompanionSection.secondScreen(a, prefId, w == 2 ? CompanionSection.OFF : w == 1 ? CompanionSection.FREE : CompanionSection.PHYSICAL);
                    d.dismiss();
                    showValue();
                }).setNegativeButton("Cancel", null).show());
        showValue();
        show.view.setVisibility(View.GONE);
        list.addView(show.view);
        load();
    }

    private int showIndex() {
        String ss = CompanionSection.secondScreen(a, prefId);
        return ss.equals(CompanionSection.OFF) ? 2 : ss.equals(CompanionSection.FREE) ? 1 : 0;
    }

    /** The row's value and its tile, which follows the value as on the game page (GameAreas.BY_VALUE) */
    private void showValue() {
        int at = showIndex();
        String from = CompanionSection.secondScreenChosen(a, prefId) ? "" : " (Settings › Screens › Companion screen)";
        show.value((at == 2 ? "Off: the companion does not load" : at == 1 ? "This screen: the companion and the overlay in the room around the game's picture"
                : "On: the second screen, a TV or beside the game") + from);
        Icons.tile((TextView) show.view.getChildAt(0), at == 2 ? "screens-android" : at == 1 ? "screen-free" : "tv-companion");
    }

    /** The companion alone, for the game's settings (dev.peanuts.settings.CompanionSection) */
    public static void companion(Activity a, LinearLayout list, String titleId, String name) { new KitRows(a, list, titleId, name, false, null); }

    View kit() { return kit; }
    View companion() { return companion; }

    private KitShelf.Item waiting(boolean companion) {
        KitShelf.Item i = new KitShelf.Item(companion, titleId, name, true);
        i.state = null;   // not read yet
        return i;
    }

    private void load() {
        Context c = a.getApplicationContext();
        new Thread(() -> {
            LibraryScanner.Title t = KitShelf.titleOf(c, titleId);
            KitShelf.Item k = kit == null ? null : KitShelf.kitOf(c, dev.peanuts.build.PnkFeedClient.entryFor(c, titleId), titleId, name, t);
            if (k != null && k.state == KitShelf.State.NONE && Upstream.profiles().containsKey(titleId)) k.state = KitShelf.State.DONE;
            post(k, KitShelf.companionOf(c, null, titleId, name, t));   // what is installed at once; the catalog may take the network
            Map<String, List<CompanionPort.Item>> all = KitShelf.catalog(false);
            post(k, KitShelf.companionOf(c, all == null ? null : all.get(titleId), titleId, name, t));
        }, "kit-rows").start();
    }

    private void post(KitShelf.Item k, KitShelf.Item c) {
        a.runOnUiThread(() -> {
            if (a.isFinishing() || a.isDestroyed()) return;
            companion.show(c);
            if (kit == null) GamePage.companionSays(titleId, KitShelf.line(c));
            show.view.setVisibility(c.have != null ? View.VISIBLE : View.GONE);
            if (k == null) return;
            KitShelf.Item was = last;
            last = k;
            kit.show(k);
            if (changed != null && was != null && (was.state != k.state || !java.util.Objects.equals(was.have, k.have))) changed.run();
        });
    }
}
