# Fill, HUD at the edges, field of view and view height: a game's rows (personal build fold12, fold13)

Three games have them: Super Mario Odyssey 1.4.1, The Legend of Zelda: Breath of the Wild 1.9.0 and Mario Kart 8 Deluxe 4.0.1. This page is for
writing the rows of another game in its `dm/games/<title ID>/game.tsv`. Everything is exact-build: a row names the main NSO's build ID
(the `main=` of one of the profile's `build` rows), and a row of another build is left out.

## What a row says

A row patches one 32-bit word of the game's main at load, before its code is sealed. Every row carries the word it expects there, as the bytes
are in the file (little-endian: `fdiv s0,s0,s1` is `0018211e`). The loader checks all rows first and writes none if one word differs, so a wrong
row cannot half-patch a game. Offsets are `m0x<offset>` in the main image (the text at 0, as the packer's `main.patched.bin`).

Where an offset comes from: disassemble the game's main (the decompressed NSO: the pack's `main.orig.bin` or `main.patched.bin`, or the update's
ExeFS `main`) and find the site; read the expected word in `main.patched.bin`, and check that no line of the pack's `main.changed.tsv` covers it
(the rewriter may have changed that word). A `new word` is assembled for that offset (keystone, or any AArch64 assembler).

## Fill: the picture at the screen's shape (`aspect_plan`)

Game settings › Display › Fill passes the screen's shape (`DM_VK_PICTURE_ASPECT=w:h`) and the loader writes each row for that shape
(`dm/host/aspect_plan.h`). Without a row for the pack's build, Display offers no Fill.

`aspect_plan  <build>  <kind>  m0x<offset>  <expected>  [<new word>]`

| kind | fields | what it writes |
|---|---|---|
| `ratio_fmov` | 4 | an FDIV or LDR that leaves the 16:9 ratio in a float register becomes `FMOV Sd,#imm8`, the nearest of the shape (within 3.2 %) |
| `ratio_f32` | 4 | a float 16/9 in data becomes the shape |
| `ratio_movz`, `ratio_movk` | 4 | the two halves of the float 16/9 built in a register |
| `width_movz`, `width_u32` | 4 | a 16:9 width (in a MOVZ, or in data) becomes the shape's width |
| `area_width_u32`, `area_height_u32` | 4 | a width and a height that change together, about the same pixel count |
| `nop` | 4 | a BL the shape makes needless |
| `layout_height_bl` | 4 | a BL returning the 2D layer's 720 height becomes `MOVZ W0,#h` (taller screens only) |
| `word` | 5 | the new word, as it is (moving instructions around to make room) |
| `tall_word` | 5 | the new word on a screen taller than 16:9 only (else the expected word stays) |
| `page_adrp` | 5 | an ADRP (new word: `adrp xN,#0`): its page becomes the loader's page of shape numbers |
| `page_ldr_scale` | 5 | an `LDR St,[xN]` reading shape / (16/9): multiply a 16:9 ratio by it |
| `page_ldr_tall` | 5 | an `LDR St,[xN]` reading tall = (16/9) / shape on a taller screen, 1 otherwise: multiply a 720 height by it |
| `page_ldp_half` | 5 | an `LDP St1,St2,[xN]` reading 0.5, then 0.5 × tall |
| `page_ldp_h360` | 5 | an `LDP St1,St2,[xN]` reading 0.5, then 360 × tall: half a 720 layer, taller (whatever the layout's own lyt1 frame says) |
| `page_ldr_h360` | 5 | an `LDR St,[xN]` reading 360 × tall |
| `tall_f32_movz` | 4 | a `MOVZ Wd,#hi,LSL #16` holding a float's top half becomes that float × tall (its MOVK of the low half: a `tall_word` NOP) |
| `wide_f32_movz` | 4 | the same with wide = shape / (16/9) on a wider screen, 1 otherwise: a 640 half width |
| `page_ldr_w640` | 5 | an `LDR St,[xN]` reading 640 × wide |
| `page_ldp_half_hw` | 5 | an `LDP St1,St2,[xN]` reading 0.5 × tall, then 0.5 × wide: half a layout's height and width, grown both ways |
| `page_ldr_wide` | 5 | an `LDR St,[xN]` reading wide = shape / (16/9) on a wider screen, 1 otherwise: multiply a 1280 width by it |
| `call_ratio` | 4 | an FDIV or LDR leaving the 16:9 ratio becomes a BL to a stub reading the shape from the page (live: follows Fit / Fill, a fold, a turn) |
| `tail_ratio` | 4 | the same where the site's next word is a RET (a B to the stub, which returns) |
| `call_layer_h`, `call_layer_w` | 4 | a BL returning the 2D layer's 720 height (or 1280 width) becomes a BL to a stub reading it from the page (live) |

The page kinds need free registers and a free word or two: look for a save of a register the function never uses, a value loaded twice, or a
result nobody reads (the comments above each game's rows say which). The page is neutral at 16:9 (scale 1, tall 1).

Examples (Breath of the Wild 1.9.0, its 2D projection 0xf72d50):
```
aspect_plan	cd57b23fa4bbad65803d9788c01821ee	ratio_fmov	m0x10edb0c	0018211e
aspect_plan	cd57b23fa4bbad65803d9788c01821ee	page_adrp	m0xf72d58	fcb300f9	09000090
aspect_plan	cd57b23fa4bbad65803d9788c01821ee	word	m0xf72d64	210c402d	210040bd
aspect_plan	cd57b23fa4bbad65803d9788c01821ee	page_ldp_h360	m0xf72d68	00102c1e	2009402d
aspect_plan	cd57b23fa4bbad65803d9788c01821ee	word	m0xf72d7c	6388201e	4340211e
```
Mario Kart 8 Deluxe 4.0.1, a 2D view's half height and its MOVK:
```
aspect_plan	158c0c7399aabd7bf83795c2ef3484c7	tall_f32_movz	m0x3cec0c	0a73b852
aspect_plan	158c0c7399aabd7bf83795c2ef3484c7	tall_word	m0x3cec10	0a009072	1f2003d5
```
Finding the sites: the 3D camera's ratio is where the game's perspective projection gets its aspect (with sead, the PerspectiveProjection field
+0xb0, set by its set/constructor functions or stored inline next to the dirty flag +0x8). The 2D layers' frame is the orthographic projection
the layout's draw info gets (nn::ui2d DrawInfo::SetProjectionMtx), built from the layout's lyt1 size or from fixed rectangles.
`aspect_plan_untested 1` makes Fill say the rows were not seen on a device.

Live (fold13, `DM_FILL_LIVE=1`): the page is rewritten when Fit / Fill changes, the phone folds or turns (`nxhost_aspect_set`); rows that read the page
(the `page_*` and `call_*` kinds, `tail_ratio`) follow at once, the others (`ratio_fmov`, `*_movz`) keep the shape of the start. A game that copies a
value once (Mario Kart 8 Deluxe's 2D views) keeps it until the next start.

## HUD at the edges (`hud_fill`)

With taller 2D layers the HUD is right but bunched in the middle. At Prepare, or (fold13) at the first start with Fill on a screen the pack has
no overlay for (a wait screen "Preparing the HUD for this screen…": `MainActivity.launchHud`, `HudMakeUi`, `PackService` MSG_HUD; it is kept in the
pack, stamped with the app's commit and the game version, and made again when either changes), `dm/tools/hud_fill.py` makes a RomFS overlay from the player's own
files with the edge panes moved by (height − 720) / 2 (botw also makes each layout's lyt1 frame 1280 × height, which the 2D rows draw), and the launcher adds it when Fill's layer is within 48 lines of its height.

```
hud_fill	1152                              the layer height made (one overlay a row)
hud_fill_engine	botw                          smo (the default), botw or mk8: how the files are laid out
hud_fill_layout	<RomFS path> ...                  the archives
hud_fill_force	<RomFS path>	<pane>	up|down     a pane moved whatever its place
```
The launcher adds the overlay only when the aspect plan in force has a row that makes the layers taller (`layout_height_bl`, `page_ldp_half`,
`page_ldr_tall` or `tall_f32_movz`).

Layer sizes (personal build fold13). An overlay is made for a 2D layer size W × H: for a screen of shape s = w/h, below 16/9 − 0.02 the layer is
1280 × even(720 · (16/9) / s) (taller), above 16/9 + 0.02 it is even(1280 · s / (16/9)) × 720 (wider: 20:9 is 1600 × 720), else no overlay
(`hud_fill.layer_size`). On a wider layer the side panes move by (W − 1280) / 2 toward their side with their TX keys (smo |x| ≥ 360, botw |x| ≥ 250,
mk8 screen |x| ≥ 0.19 W), full-screen pictures get w × W/1280 (W keys, FLPA target 8), botw's lyt1 frame becomes W × 720; a pane in a corner moves
along y on a taller layer and along x on a wider one. A taller size makes the same bytes as a `hud_fill <H>` row did. botw and mk8 also make one decision
for a block of siblings the rule cuts (content boxes in one quadrant, within 24 of each other): it stays when a member left is fixed (a pane at its parent's
centre drawing at the edge, or the code-placed mini-map), else it moves as a whole. Breath of the Wild's block beside the mini-map (sensor, sound,
temperature, time, weather) stays where the 720 frame has it, as the mini-map does, with `EnergyMeterDLC_00` and `Time_00` beside it.

Which sizes Prepare makes (`scripts/pack_android.py` `hud_sizes`): each `hud_fill <H>` row (folder `hud_fill/<H>`, pack.tsv `hud_fill	<H>	hud_fill/<H>`,
as before), then one per screen shape of the device: `PN_HUD_SHAPES="w:h,w:h,..."` when set, else `hud_shapes.txt` (a `w:h` a line, `#` comments) in the
folder that holds the `packs` folder of the pack (`<files>/hud_shapes.txt` for `<files>/packs/<TITLE>`). Those are `hud_fill/<W>x<H>`, pack.tsv
`hud_fill	<W>x<H>	hud_fill/<W>x<H>`. Sizes less than 48 lines (taller) or columns (wider) apart are one overlay: the profile's, else the first. A
profile with `hud_fill_layout` rows gets the device's sizes even without a `hud_fill` row. botw takes about 30 s a size (the 33 MB Yaz0 of
Common.sblarc compressed again); a size is made once. `hud_fill.py <romfs> --show --shape 20:9` prints what moves.

## HUD placed live (`hud_anchor`, fold14): no overlay, no Prepare

The same moves as `hud_fill`, made while the game runs instead of in files: nn::ui2d works out each pane's world matrix in `Pane::Calculate`, and an
`hud_anchor` row makes the word just after it a B to a stub (`dm/host/hud_anchor.h`) that, for a pane its `hud_pane` rows name, adds the 2D layer's
extra half height (half width) to the matrix's translation or scales a full-screen picture. The numbers are in a page the host rewrites when Fill, a fold
or a turn changes the shape (`nxhost_aspect_set`, with live aspect rows): the HUD follows at once. With these rows the launcher passes `DM_HUD_PLAN`
and no overlay, and Prepare makes none (an older pack's overlay is left out).

```
hud_anchor	<build>	m0x<off>	<expected>	x<obj>	pos=[x<r>:|sp:]<off>[:<stride>]	name=<form>	[parent=<off>]	[layout=x<r>[/*<off>...]/<form>]
		[skip=<off>:<bit>|eq<v>|ne<v> ...]	[rows=<off>:<stride>]	[size=<off>]	[gate=w<n>]	[axes=y|x|xy]	[default=centre]	[ydown=1]
		[scale=m0x<off>|x<r>[/*<off>...]/<off>[:<stride>]]	[mat=<x>[.<x>...]/<y>[.<y>...][/corner]]
hud_word	<build>	m0x<off>	<expected>	<new word>
hud_pane	<build>	<layout>	<parent>/<pane>	<action>[,<action>...]     up down left right auto_y auto_x stretch_y stretch_x
```
- The site: the word after the world matrix is stored, reached by every path that leaves one, with the pane (and what the layout key starts from) in
  registers (not x9-x13, x16, x17). The word must be a load or store (not PC-relative), a MOV-type immediate, an ADD / SUB immediate or a MOV
  register (not into SP); it runs first in the stub.
  `gate=w<n>`: nothing when w<n> is 0. `axes`: the layer growths the game's 2D rows draw (y by default).
- The host knows no UI library: the row declares where this one keeps what the stub reads (offsets `0x` and lower-case hex, or decimal without a leading 0; at most 20 fields a row). The build (`build.gradle` hudPlanOf) takes exactly the rows the host takes: a row the host would refuse fails the
  build instead of leaving the HUD centred on the device (test_hud_anchor's parity corpus runs both). `pos`: the translation it moves, x at
  `<off>`, y at `<off>+<stride>` (default 4, a vec2), in the object or in register `x<r>`. `name`: `<off>:<max>` a string in the object, `*<off>:<max>` a
  pointer to one, `id:<off>` a 32-bit id (a `hud_pane` row names it `#<8 hex>`), or `@<op>[.<op>...]:<max>` a string found by a path (below). `parent`:
  the pointer to the parent, whose name (same form) is the key's middle part. `layout`: from `x<r>`, through pointers (`*<off>`, a null one leaves the
  object alone), then a name form (up to 64 characters).
- A name path, for a library that keeps no name in the object (only in a resource, through offsets and an index): up to 8 ops between `.`, on a place `p`
  and a base `b` that both start at the object (the start of the layout's path: where its `*<off>` steps end):

  | op | does |
  |---|---|
  | `*<off>` | `p` = the pointer at `p + off` (8-aligned); a null one: no name |
  | `+<off>` | `p` = `p + off` (1..4095) |
  | `r<off>` | `p` = `p` + the u32 at `p + off` (4-aligned): an offset from where it is kept |
  | `b` | `b` = `p` (remember this place) |
  | `br<off>` | `p` = `b` + the u32 at `p + off`: an offset from the remembered place |
  | `i<off>*<stride><<n>` or `i<off>*<stride><b<off2>` | `p` = `p` + stride (1..65535) x the u32 at the object's `+ off`, while it is under `n` (1..65535) or under the u32 at `b + off2`; else no name. At most one |

  Then the string at `p` (at most `<max>` characters). A u32 offset of 2^24 or more is no name too; no name reads as the empty name (as a null
  `*<off>:<max>`; for the layout: the object is left alone). Each read is a load the stub makes in the game's memory: the bounds and null checks are
  what keeps it in the resource, so give the bound the data's own count where there is one. Xenoblade Chronicles' layer groups
  (`layer::LayerDataAccGrp::getGroupName`: res = [obj + 0xc0], R = res + u32[res + 0x3c], entry = R + u32[R] + 0x1c x index (index = obj + 0x358, under
  the count u32[R + 4]), name = R + u32[entry + 0x18]): `name=@*0xc0.r0x3c.b.r0x0.i0x358*0x1c<b0x4.br0x18:63`.
- A layer whose origin is its top-left corner (Xenoblade Chronicles' `layer::`): `default=centre` moves every object by the growth half (+x, +y), so
  the 16:9 frame stays in the middle and the layer keeps its target's size; `name` may then be left out (no `hud_pane` rows: every object centred).
  `pos=sp:<off>`: a matrix on the game's stack. `scale=`: the translation's unit (the growth, in layout units, times the floats at `<off>` /
  `<off>+<stride>`, found from a module word `m0x<off>` or `x<r>` through `*<off>` pointers). `ydown=1`: up is -y for the up / down actions.
  `skip=<off>:<bit>`: left alone while that bit of the byte at `<off>` is set; `skip=<off>:eq<v>` / `skip=<off>:ne<v>`: while that byte is / is not
  `<v>` (0..255). Up to 4 `skip` fields (any one leaves the object alone). `rows`: the two rows of 4 floats `stretch_*` scale (the translation's lanes kept); `size`: width,
  height. Without `parent` / `layout` that part of the key is empty; without `rows` the stretch actions do nothing at that site. nn::ui2d, as the three
  games' rows declare it: `pos=0x7c:16 rows=0x70:16 size=0x50 skip=0x58:6 parent=0x18 name=0xb8:24 layout=x21/*0xc0/*0x30:64` (bit 6 of the flags: the
  game's own world matrix).
- `mat=<x>[.<x>...]/<y>[.<y>...][/corner]`: the stretch on a matrix that is not two 16-byte rows (a 2x3 float matrix, translation first, as Xenoblade
  Chronicles' `layer::LayerResMatrix`): the floats at pos's x offset + each `<x>` (1..4 terms, 4..4092, 4-aligned) are what `stretch_x` scales, those at
  + each `<y>` what `stretch_y` scales, by the layer's growth along that axis (width / 1280, height / 720). The translation is scaled with them, after the
  moves (`default=centre`, up / down / left / right): the object is stretched about the screen's centre, so a 16:9 cover (a black fade, a dim, a blur)
  becomes the whole layer, whatever its place. `/corner`: a layer whose origin is its corner, its 16:9 frame moved to the middle by the growth half
  (`default=centre`, at this site or at the parent's): the translation less the growth half, then scaled (t' = q (t - growth half)); without it,
  t' = q t (a layer whose origin is the screen's centre). Not with `rows`. A stretch row should name the cover alone: the moves of that axis
  come before the scale, so `up` with `stretch_y` would shift it off. Xenoblade's TopGrp: `mat=0x8.0x14/0xc.0x10/corner` (x' = tx + m[2] x +
  m[5] y, y' = ty + m[4] x + m[3] y: `layer::LayerObjTopGrp::applyEnd` 0x8be938 composes them so).
- `hud_word`: Layout::Calculate's `AND W3,W20,#1` made `MOV W3,#1` (every matrix worked out each frame), so a pane that does not move follows a fold too.
  A game with its own Layout::Calculate (Breath of the Wild's 0xf62598) needs the same row there too.
  Safer still, and needed for Breath of the Wild (its layouts reach the root by other paths with the flag clear: the HUD did not follow a turn on the
  Fold): Pane::Calculate's own TBZ on that flag (0x2774c) made a NOP, so every shown pane is worked out each frame whoever calls it.
- A `hud_pane` row is matched by the anchors that can give its names: its layout part is there exactly when the anchor has `layout=` (`-` for none),
  its pane name exactly when it has `name=` (an empty one, `<layout> /`, is the object of an anchor without `name=`: with `default=centre` and a
  layout id, `hud_pane <build> #0000fb65 / up,left` moves that root, every other root centred), its parent only with `parent=`; each no longer than
  that anchor reads (layouts up to 64 characters, names up to 63). `#<8 hex>` is an id only for an anchor that reads one (`id:`); a row no anchor
  can give is refused. Nameless `default=centre` anchors and named ones mix in one plan.
- A pane is named by its layout, its parent's name (empty for the root) and its own: Parts sub-layouts are worked out under the host layout's name and
  repeat pane names (N_Pos_00, W_Base_00...). `stretch_*` scales the matrix's axes, not its translation (a picture under a moved parent keeps its place),
  and, with a `hud_stretch_min <height> <width>` row, only while the pane's own size (which size keys change; not its scale) is at least that tall
  (`stretch_y`) or wide (`stretch_x`): Breath of the Wild's row is `360 640`, its map capture, 1500x720 on the full map, is shrunk to 192x192 in the
  mini-map and keeps its shape there. No row: every size stretches (Super Mario Odyssey's wipe bars grow from 0 to 360 tall, Mario Kart 8 Deluxe's 6P
  views are 424 wide).
  `auto_*` tests the pane's place each frame: while an animation slides it across the threshold it jumps by the growth once (the files' keys were smooth).
- `hud_pane` rows: `dm/tools/hud_anchor_rows.py <romfs> --build <build> --game <id>` runs the profile's `hud_fill` engine on a 1280x1152 and a 2240x720
  layer and prints what changed, by the layout's lyt1 name (what the game's Layout keeps). `auto_y` / `auto_x` (a pane an animation slides into a
  corner) move only while the pane stands at an edge (`hud_edge_at`'s y and x).
- **Finding everything the HUD shows** (what the rules miss): `DM_HUD_TRACE=1` in the game's settings, with the profile's `hud_anchor` row (at 16:9
  too). The stub sends each layout/parent/pane the game works out, once each, and the log gets `hud_trace <layout> <parent>/<pane> <actions or ->`. Play
  through every screen (HUD, map, inventory, weapons, messages, names of places, shops, pause), then `dm/tools/hud_trace_report.py <log> --romfs <romfs>`
  lists the layouts shown with no row and their panes at an edge or full screen in the files. Every nn::ui2d pane passes there: nothing shown is missed.
- nn::ui2d's fields, the same in the three nn::ui2d games (declared in each one's row): DrawInfo + 0xc0 the Layout during Layout::Calculate, Layout + 0x30 its
  name, the pane's name + 0xb8, its world matrix + 0x70 (3 rows of 4 floats), its size + 0x50 / + 0x54 (read in Breath of the Wild 1.9.0; in the two
  others by the same layout, not checked). Sites: Breath of the Wild 1.9.0 m0x27ae4 (MOV W22,#1, x19, x21; Layout::Calculate's AND m0x25c9c),
  Super Mario Odyssey 1.4.1 m0x9095d0 in Pane::Calculate 0x909494 (MOV W22,#1 as ORR `f6030032`, x19, x21; AND m0x903d38 and eui's m0xa19b54), Mario Kart 8 Deluxe 4.0.1 m0x592dec and m0x592e2c (LDR X23,[X19,#0x28],
  x19, x21, gate=w22; AND m0x591424 and the game's own Layout::Calculate's m0x732658). The three nn::ui2d games have rows (`dm/games/0100000000010000/README.md`,
  `dm/games/0100152000022000/README.md`), and Xenoblade Chronicles: Definitive Edition too (Monolith's layer library: `dm/games/0100FF500E34A000/README.md`); Mario Kart 8 Deluxe's 2D layer keeps its launch size, so a fold or a change of Fill needs a restart there.

## Field of view (`fov_plan`, live)

With `DM_FOV_LIVE=1` (the personal build sets it), Display › Field of view (100 % to ×3; below 100 % showed nothing on the Fold) changes the 3D view while the game runs: the camera code
reads a factor from a page the slider writes (`dm/host/fov_plan.h`). 100 % is exactly the game's own.

`fov_plan  <build>  <kind>  m0x<offset>  <expected>  <new word>`

| kind | what it writes |
|---|---|
| `word` | the new word as it is |
| `adrp` | an ADRP (new word `adrp xN,#0`): its page becomes the factor's |
| `ldr_k` | an `LDR St,[xN]` reading k (1.0 at 100 %): multiply the field of view by it |
| `ldr_rad` | an `LDR St,[xN]` reading k × π/180: in place of the game's own degrees-to-radians constant |
| `clamp_fmul` | the FMUL that makes the angle in radians (new word: that FMUL) becomes a BL to a stub the loader writes after the factor page: the FMUL, then an FMIN with 170° (s31 saved on the stack, nothing else touched). Needed for a large k: at 180° or more the projection turns over |

Where: the call that sets the projection's field of view (with sead, PerspectiveProjection::setFovy, which stores +0xa0 and takes sin/cos/tan of
half of it), every frame, from the active camera. A game that converts degrees there (`ldr s?,[x?,#π/180]` then FMUL) needs only `adrp` +
`ldr_rad` on that pair, and `clamp_fmul` on the FMUL after it. The stub is reached by a BL, so it must be within 128 MiB of the site
(the modules and the page after them are, in the module arena). Examples:
```
fov_plan	b424be150a8e7d78701cbe7a439d9ebf	adrp	m0x5adf38	684700b0	08000090
fov_plan	b424be150a8e7d78701cbe7a439d9ebf	ldr_rad	m0x5adf3c	02fd4abd	020140bd
fov_plan	158c0c7399aabd7bf83795c2ef3484c7	ldr_k	m0x3cc31c	1f110071	010140bd
```
### View height (`shift_add`, fold13)

Display › View height (−50 % to +50 %, 0 is the game's) moves the 3D picture up or down without turning the camera: the projection's centre moves
by that share of the view height (an off-centre projection, as a camera lens shift). On a Fill screen taller than 16:9 the game shows more above and
below, and its character sits in the middle; around +15 % gives back the 16:9 framing, the character low on the screen. It shows only when the plan
has `shift_add` rows.

| kind | what it writes |
|---|---|
| `shift_add` | the expected word is a load of the projection's vertical offset (not PC-relative); the new word is `FADD Sd,Sd,S31` on its register. The site becomes a B to a stub after the factor page: the load, then the offset plus the slider's value (x16 and d31 saved on the stack). A B, not a BL: fine in a leaf function |
| `shift_set` | (fold13c) the expected word is any load or store that is not PC-relative and leaves Xn alone; the new word is `STR S31,[Xn,#imm]`. Same stub, the store in place of the FADD: the slider's value is written as the offset y of one projection (Xn), in the game camera's own per-frame update after the game wrote it. The HUD's projections keep their centre |

With sead (all three games' engine), `PerspectiveProjection` keeps its offset at +0xb4 (x, y): `doUpdateMatrix` loads it with `ldp s4,s5,[x0,#0xb4]`
(the row's FADD is on s5), and the screen-to-world helpers next to it `ldr s?,[x0,#0xb8]`; they all need the row, or touches and aims would be off.
sead also recomputes a projection only when its dirty byte (+0x8) says so: `word` rows that NOP the `cbz w8` after `ldrb w8,[x0,#8]` in
`Projection::getProjectionMatrix`, `getDeviceProjectionMatrix` and `project` make it recompute every call (a few multiplications), so the slider shows
at once even while nothing else moves. Super Mario Odyssey 1.4.1:
```
fov_plan	b424be150a8e7d78701cbe7a439d9ebf	word	m0x967cc4	48010034	1f2003d5
fov_plan	b424be150a8e7d78701cbe7a439d9ebf	shift_add	m0x9683d4	0494562d	a5283f1e
fov_plan	b424be150a8e7d78701cbe7a439d9ebf	shift_add	m0x9684ac	03b840bd	63283f1e
```
fold13e: those `shift_add` rows sit in the shared doUpdateMatrix, so every perspective projection would move, the HUD's too (MK8 and BOTW
draw theirs with one). The stub now skips a projection whose near and far are exactly 1.0 and 10000.0: sead's defaults, which the HUD and 2D layer
projections of all three games keep and their cameras never have. So the same rows serve any sead game, found by
`dm/tools/find_sead_projection.py`. `shift_set` stays for a game where that test does not hold: one row in the camera's own update (MK8 would be
`m0x3cc3d0 081d41f9 1fb800bd`, BOTW `m0x10edae4 76620039 7fca00bd`, SMO `m0x73deb4 6bca01bd 7fba00bd`).

`dm/tools/find_sead_projection.py <main>` finds these sites in another sead game (to check by hand, then write as rows).

A `DM_OPTION_PATCHES` env line on the same words makes the rows fail their check: the game starts as shipped, with a [RED] line in the log.

## Camera matrix (`cam_matrix`): Fill, field of view and View height on any engine (prototype)

One row per game drives all three settings from the 4x4 float projection matrix the camera stores, whatever the engine (sead, Unity, Unreal,
REDengine, an in-house one). It is a `fov_plan` row, so it goes in with the other camera rows, and it carries Fill too: with it, Display offers Fill
(`Profile.camMatrixMatches`) and no `aspect_plan` row is needed for the 3D view.

`fov_plan  <build>  cam_matrix  m0x<site>  <expected>  A|B  x<n>  <offset>  [ysign=-]  [native]  [fill]  [hfov]  [skip=<off>:<float>]  [skip=...]`

- `site`: a word just after the matrix's last store, while `x<n>` still holds the object (the matrix is at `x<n> + offset`). It must be a load or
  store that is not PC-relative (the last `str`/`stp`/`st1` of the matrix itself is the best site: it runs first in the stub), or the function's `ret`.
  The site becomes a B to a stub after the factor page; the stub runs the site's word, saves x16, x17, q29-q31 and NZCV, edits the matrix, and branches
  back (or returns, for a `ret`). `x<n>` is read after the site's word ran; it cannot be x16, x17 or sp. The offset is a multiple of 4 up to 4092.
- `A|B`: where the matrix keeps its terms. A: rows, column vector (sead: `clip = M v`): P00 at +0, P11 at +20, T (view z to clip y) at +24, W (view z
  to clip w, ±1) at +56. B: the transpose (Unity's column-major GL matrix, and D3D / Unreal row-vector matrices): T at +36, W at +44. P00, P11 and
  P33 (+60) are at the same place in both. A tool or a look at memory tells them apart: the ±1 is at +56 (A) or +44 (B).
- What the stub does: nothing when P33 ≠ 0 (orthographic: HUD, directional shadows) or when |P11 / P00| is not 16:9 within 1 % (cubemaps, 1:1 shadow
  maps, split screen, a matrix it already changed). Else P00 ×= ax / z and P11 ×= ay / z, with s the Fill shape (width / height), n = 16/9,
  ax = min(1, n / s) and ay = min(1, s / n): a wider screen keeps the vertical field of view (Hor+), a taller one keeps the 16:9 horizontal field of view
  and gains height (Vert+): the picture never zooms in, it shows more. z is the Field of view factor on tan of half the angle (1 at 100 %; 300 %
  turns 60° into about 120°, never past 180°, so no clamp is needed). View height p (−0.5..0.5) moves NDC y by −2p: T −= 2p × W (p of the view height; the picture goes
  down for p > 0 where NDC y points up, as with `shift_add`), whatever the handedness, since W carries it; `ysign=-` turns it the other way for a game whose y is flipped. The z
  row is never touched (reversed Z, infinite far, 0..1 or −1..1 depth are all fine), nor the TAA jitter (P02, P12 get no scale; T only gets an add).
  At Fit, 100 % and 0 the matrix comes out bit for bit as the game made it.
- `skip=<off>:<float>`: the matrix is left alone when the float at `x<n> + off` holds that value; with two `skip=` fields, when both do (sead's
  perspective HUD camera, near 1 and far 10000: `skip=<near's offset>:1 skip=<far's offset>:10000`, the offsets read in your game). Up to two.

The page: the factor page of the other rows, with Fill's ax and ay (`FOV_SLOT_CAM_AX`, `_AY`, written at load from `DM_VK_PICTURE_ASPECT` and,
with `DM_FILL_LIVE=1`, by `nxhost_aspect_set` on a fold, a turn or Fit / Fill) and the 16:9 band. With `DM_FOV_LIVE=1` the Field of view and View height
sliders show (the row counts as both); without it, the plan's `cam_matrix` rows alone are written (100 %, 0) when the game starts with a Fill shape
or with Fill live, so Fill works on its own.

`fill` (fold13v): Fill keep width, beside a game's `aspect_plan` rows. Those give the 3D camera the screen's shape s and keep its vertical field
of view, so on a screen taller than 16:9 (the Fold unfolded) the sides are cut (Hor-). A `fill` row takes matrices of shape s (the band follows s)
and, with keep width on, scales P00 and P11 by s / (16/9): the 16:9 width is back and more shows above and below (Vert+); a wider screen is already
Hor+ and stays as it is. It never applies the field of view or View height (the plan's own rows do: one source each), and it needs no `word` row.
Keep width is Display › Fill, keep width (`DM_FILL_KEEP_WIDTH=1` at the start) or the in-game panel's Fill · width (live, `nxhost_keep_width_set`);
off, or at Fit, the band is empty and every matrix is left as the game made it. Fill rows are not mixed with other `cam_matrix` rows in one plan (the
loader drops them). sead games: the site is the projection updater's `strh w8,[Xn,#8]` just after the virtual doUpdateMatrix (`ldr x8,[x8,#0x58]`;
`blr x8`), the matrix at Xn+0xc, `skip=0x98:1 skip=0x9c:10000` for the perspective HUD: Breath of the Wild 1.9.0 m0xeb4498, Super Mario Odyssey
m0x967ce4 / m0x967d68 / m0x967e00, Mario Kart 8 Deluxe 4.0.1 m0x61b8d8 / m0x61b954 / m0x61b9e8. Culling built from the camera's own fov and aspect
may pop objects at the new top and bottom edges.

fold13x: the matrix alone was not enough. Breath of the Wild's lighting and shadows follow its projection's own fovy and tan, not the matrix:
with `fill` rows the shadows slid and showed where nothing cast them. Keep width is now made at the camera's angle with `fovy_keep` rows
(`fov_plan <build> fovy_keep m0x<site> <expected BL or B> s<n>`, plus the game's `fn_tanf` and `fn_atanf` PLT rows): the call that hands the game
camera's vertical angle in radians (after the Field of view rows) to its sead projection becomes a call to a stub that gives it
2 atan(tan(a/2) x (16/9) / s) on a screen taller than 16:9 (FOV_SLOT_KEEP, 1 otherwise: the angle bit for bit), so everything the game derives
from the projection agrees, as with the Field of view slider. Sites: Breath of the Wild 1.9.0 m0x10edadc (bl setFovy, s0), Super Mario Odyssey
m0x5adf58 / m0x5ae098 (b / bl al's set(near, far, fovy, aspect), s2) and m0x7b3518 (bl setFovy wrapper, s0), Mario Kart 8 Deluxe 4.0.1
m0x3cc33c (bl setFovy, s0). `fill` cam_matrix rows still parse, but no profile uses them.

fold22, three fixes for every game:
- **Keep width with screen render.** Screen render (`screen_reg` rows, `DM_SCREEN_RENDER=1`) only ever runs on Fill, and Fill keeps the 16:9 width
  (fold18), but the launcher never passed `DM_FILL_KEEP_WIDTH=1` there: a vertical field of view engine kept its angle on the taller image and lost
  its sides unless its profile widened the angle itself. The loader now takes keep width as on with screen render (`DM_FILL_KEEP_WIDTH=0` turns it
  off): `fovy_keep` and `hor_plus` rows widen the angle, and `cam_matrix` rows scale the matrices of the screen's shape. An engine that keeps the
  horizontal field of view itself (Unreal's default, MaintainXFOV) would then be widened twice: its `cam_matrix` row says `hfov`, and keep width
  leaves its matrices as the game made them (Stray's row has it; nothing changes for Stray).
- **`hor_plus` follows the screen, not the camera.** `fov_plan <build> hor_plus m0x<site> <expected> 00000094` (plus the game's `fn_tanf` and
  `fn_atanf` rows): the site, a BL or any word, becomes a BL to a stub that turns s0, a vertical angle in degrees, into 2 atan(f tan(s0 / 2)), at most
  170 degrees, with f the same page factor as `fovy_keep` ((16/9) / s on a screen of shape s taller than 16:9 with keep width on, else 1: the angle
  then comes back bit for bit, held under 170). It used to take f from s1, the aspect the game passed with the angle: a camera of its own shape (a
  menu's model view, a portrait camera) was widened even at Fit, and the camera's shape rather than the screen's set how much. s1 is no longer read
  (it is still kept, with x1-x3 and s2-s4). Xenoblade Chronicles: Definitive Edition's code that computes s1 = (16/9) x the page's `_AY` before its
  `hor_plus` BL worked around it: it is now unneeded but harmless (same angle, measured on its main in Unicorn), and stays as is.
- **Rows:** up to 128 `fov_plan` rows a main build (was 32; a plan with more is refused whole). Each row has a 256-byte stub slot after the factor
  page: one 16 KiB code page up to 64 rows, as before, two past that.

Pitfalls. The stub edits the matrix in place: the site must be where the matrix is made each frame (the producer), not a reader of a matrix nobody
rewrites, or a field of view would be applied again each frame (Fill alone is caught by the 16:9 band). Whatever the game derives from the matrix
(view × projection, its inverse for lighting, the previous frame's for motion vectors, culling planes) must be computed after the site; culling built
from the fov and aspect values elsewhere can make objects pop at the new edges. Do not mix with an `aspect_plan` row that already gives the camera the
screen's shape: the matrix is then not 16:9 and the row does nothing (no double Fill, but no field of view or View height either). Choose one.

Finding the site. In a disassembler (Ghidra, IDA, Binary Ninja, or `llvm-objdump -d` on the decompressed main):
1. Find the function that builds the projection. Its signs: a `tan` (or `sin`/`cos` then FDIV) of half the field of view, a division by the aspect
   (often `fdiv` with a value near 1.777), `fmov s?,#-1.0` (or `#1.0`) stored at +56 or +44 from the matrix's start, the near and far in an
   `(f+n)/(n-f)` and a `2fn/(n-f)`. With sead it is `PerspectiveProjection::doUpdateMatrix` (`dm/tools/find_sead_projection.py` finds it; the
   matrix is in the projection object, layout A). Unity: `Matrix4x4f::SetPerspective` / `Camera::GetProjectionMatrix` in the native code (the
   −1 at +44, layout B). Unreal: the end of `FMinimalViewInfo::CalculateProjectionMatrix` (layout B, reversed Z), and set `bConstrainAspectRatio` to 0
   with a `word` row or the engine adds black bars.
2. Find the last store of the 16 floats (`stp q?,q?,[x?,#..]`, `st1 {v?.4s-v?.4s}`, `str s?`): its base register and offset are `x<n>` and the
   offset (minus the store's own position in the matrix). Use that store as the site when it is not PC-relative, else the next load or store, or
   the `ret` if the function ends there and `x<n>` still holds the object.
3. Check on a device that the matrix is the one drawn (not a copy made before the site), that touches and aims still hit (screen-to-world uses the
   inverse: it must be built after the site), and fold, turn and move the sliders while playing.


## Tests

`dm/tools/tests/test_aspect_plan.py`, `test_aspect_plan_page.py` and `test_fov_plan.py` check every profile's rows (fields, kinds, a main build of
the profile, and the loader's parser), and each kind's word. `test_cam_matrix.py` checks the `cam_matrix` parser, the stub's words (Capstone) and runs the stub
(Unicorn) on sead, D3D, Unreal reversed-Z, Unity, orthographic and 1:1 matrices for several screen shapes, fields of view and View heights, with
every register and NZCV kept (`pip install capstone unicorn`; each part skips without its module). `CC=gcc` names a compiler where there is no `cc`.
