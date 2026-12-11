# Burnout Paradise Remastered (`0100DBF01000A000`)

Base game 1.0.0 (v0), SDK 9.3.0. Criterion's engine (ported by Stellar Entertainment, as [Need for Speed: Hot Pursuit Remastered](../010029B0118E8000/README.md)) on NVN, with Criterion's Bundle 2 files (`.BNDL`, `.BIN`, `.BUNDLE`) and MP4 movies (NintendoSDK_movie). Modules `main`, `subsdk0` (NintendoSDK_movie) and `sdk`.

## Status

Draft. The game keeps 238 of its 376 shaders in `SHADERS.BNDL`, a Criterion Bundle 2 of version 2, which `dev`'s `ssr_bnd2` reads with version 3's layout (#2045); this pull request adds `ssr_bnd2_v2`, a reader of version 2's own layout, so the split finds all 376. It still aborts right after its intro movie when the player's user has no picture (#2046; set one in Settings › Users meanwhile).

With a user picture and the 376 shaders (from the bundle rewritten into the layout the old reader knows, the same key set this reader gives), it played on Android at its own 60 fps with picture and sound as on the Switch ([Tested on](#tested-on)).

## Tested on

- 2026-12-06, Retroid Pocket G2 (Snapdragon G2 Gen 2, Adreno 735, Android 15, 8 GB), test app `dev.nxnative.android.peanutstest`, Turnip T30 (26.3.0-T30-1.4.359), build ID `74570fa2…` in the log. That APK also had replay performance changes that are not part of any pull request.
  - Without a user picture: the intro movie, then `Break` in `nn::image::JpegDecoder::Decode` (#2046).
  - With one: about 9 minutes, the menus, Paradise City and races, no crash and no shader missing; 60 fps throughout (the game's own pacing: it presents every frame, interval 1), GPU 4 to 11 ms and the replay's recording 5 to 8 ms a frame at 2,000 to 4,500 draws, footprint peak 2,695 MiB. The player confirmed picture, speed and sound.

## Fill and field of view (personal build)

- Seen once on a device (Fold, release .92, captures in race and in two menus): the camera and the blocks' places were right, but the HUD was stretched about 1.6 times in height and the menus with it (the rows on the GUI's frame transform never reached the path that draws). Rows in `game.tsv` (aspect_plan and fov_plan, main 1.0.0 only), worked out from the decompressed main and run in Unicorn on its two projection builders.
- The game's aspect is one number: `GetAspect` 0x1b300 (render W / H, or the PC build's preset table 0xaf9d28: auto, 4:3, 16:9, 5:4, 16:10, 5:3, when its mode word is set) feeds the global at 0xd6bd18 that every camera uses. It is left at 16:9.
- Every camera ends in one of two builders (0x14480, 0x14290: the depth signs differ) that read P00 (camera + 0x144) and P11 (+ 0x150) and write the projection (+ 0x40) and view × projection (+ 0x80). The rows scale the two values they read for a 16:9 camera only (1 % band): P11 / tall and P00 / wide (Vert+ on a taller screen, Hor+ on a wider one), then / the Field of view factor. At Fit both builders give the game's matrices bit for bit.
- HUD: Apt (EA's Flash-like player, 1280x720 stage; files in `GUIAPT/`, resource type 0x1E, "Apt Data:1:7:8" with 64-bit pointers). Rows in `game.tsv`, worked out from the decompressed main and run in Unicorn: the game renders 16:9 and Fill shows that picture on the whole screen; 0x17dc0 writes the two screen matrices every 2D draw reads (GOT 0x938, Apt's pixel frame; GOT 0x948, the 0..1 frame); its three calls go through a stub that divides their x terms by wide and their y terms by tall (release .93 divided 0x948 only: no change on the device, Apt draws from 0x938), so the HUD keeps its size and the stage grows about its centre (nothing stretched). Apt's two transform pushes (0x87a0c0 relative, 0x87a210 absolute) send each block (a child of a root: the first node, a movie, a container at its parent's origin) a third from the top up by 360 (tall - 1), from the bottom down, left and right likewise by 640 (wide - 1), whole, with its children. At Fit and on a 16:9 screen the stubs change nothing (bit for bit, checked). Full-screen menus use the same rule: their middle stays a 16:9 band, a title in the top third goes to the top edge and a button prompt in the bottom third to the bottom edge.
- Not placed: anything the game draws itself outside Apt (the boost bar has its own immediate-mode shader, `BoostBarShader`, and the map its tiles); the blocks the game builds at run time from ActionScript (`main.apt` places nothing itself) are only placed by the rule above, not one by one. Both need a look on a device.

## Builds

| Version | Display | `main` build ID | `subsdk0` build ID | `sdk` build ID |
|---|---|---|---|---|
| v0 (base) | 1.0.0 | `74570fa2709ed714006cd65c42a97dc6` | `7040311f0662e3519cf01fdaca364112` | `230994acc1eb0f13878dd155361beff3` |

## Files and shaders

- RomFS: 8,152 files, 3.96 GB: Criterion's Bundle 2 files (2,882, all version 2: vehicles, wheels, the world, `GUIAPT`, `SHADERS.BNDL`), streamed sound (`.sns`), Lua scripts and five MP4 movies (`VIDEOS/`).
- `shader_split.py` with this pull request: 376 shaders (192 pixel, 184 vertex): 138 whole GLSLC outputs in `main` and 238 from `SHADERS.BNDL`, whose 337 resources hold 242 GLSLC outputs (type 0x12, block 1). `shader_files.tsv`: `SHADERS.BNDL`. Full split 11.4 s, targeted split 0.9 s (x86-64 Linux, WSL2); the four tables of the two are the same, byte for byte, and the profile's.
- Version 2 of Bundle 2 has three blocks (offsets at +0x18, flags at +0x24) and 0x40-byte entries; `dev`'s reader takes four blocks and 0x50-byte entries for both versions, so it refuses every one of the 2,882 bundles (#2045). `dm/gfx/tools/ssr_bnd2_v2.py` claims the version after the tag (the tag is `ssr_bnd2`'s claim), reads that layout, and gives back a bundle that does not hold together in it; all 2,882 of the game's do.

## Frame rate

- 60 fps, the game's own: it presents every frame (interval 1) and paces itself; the profile only sets `present_interval display`. The player found the game's speed right at 60.

## Memory

- The memory keys are the survey's (`dm/games/profile_guess.py`); the NPDM declares 0 MB of system resource. Footprint peak 2,695 MiB in races.

## Open

- #2046; then the runs on a build of this branch.
- Fill: a look on a device at the HUD's size since the screen matrix rows (race, menus), the boost bar and the map (drawn outside Apt: they follow the blocks; their size follows the screen matrix only if they read it).
- The runs the profile rules ask for: 10 minutes or more on each driver, Qualcomm's driver, Turnip 27.0.0-R2.

On the release list from 0.2.0 (`peanuts/release-titles.txt`, so in the default APK). <!-- PEANUTS: on the 0.2.0 release list -->
