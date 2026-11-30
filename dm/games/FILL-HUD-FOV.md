# Fill, HUD at the edges and field of view: a game's rows (personal build fold12)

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

## HUD at the edges (`hud_fill`)

With taller 2D layers the HUD is right but bunched in the middle. At Prepare, `dm/tools/hud_fill.py` makes a RomFS overlay from the player's own
files with the edge panes moved by (height − 720) / 2 (botw also makes each layout's lyt1 frame 1280 × height, which the 2D rows draw), and the launcher adds it when Fill's layer is within 48 lines of its height.

```
hud_fill	1152                              the layer height made (one overlay a row)
hud_fill_engine	botw                          smo (the default), botw or mk8: how the files are laid out
hud_fill_layout	<RomFS path> ...                  the archives
hud_fill_force	<RomFS path>	<pane>	up|down     a pane moved whatever its place
```
The launcher adds the overlay only when the aspect plan in force has a row that makes the layers taller (`layout_height_bl`, `page_ldp_half`,
`page_ldr_tall` or `tall_f32_movz`).

## Field of view (`fov_plan`, live)

With `DM_FOV_LIVE=1` (the personal build sets it), Display › Field of view (25 to 400 %) changes the 3D view while the game runs: the camera code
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
A `DM_OPTION_PATCHES` env line on the same words makes the rows fail their check: the game starts as shipped, with a [RED] line in the log.

## Tests

`dm/tools/tests/test_aspect_plan.py`, `test_aspect_plan_page.py` and `test_fov_plan.py` check every profile's rows (fields, kinds, a main build of
the profile, and the loader's parser), and each kind's word. `CC=gcc` names a compiler where there is no `cc`.
