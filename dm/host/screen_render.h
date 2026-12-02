// PEANUTS(personal build fold13y): the screen mode (DM_SCREEN_RENDER=1). The game renders straight into an image of the screen's shape, at most 1280x720's
// pixel count (aspect_plan.h asp_render_size), so a HUD laid out from the render's edges (Unreal, Unity) sits at the screen's edges. The loader decides it
// once at the start (dm_screen_render_init, once main's build id is read, before the modules are mapped), from DM_SCREEN_RENDER=1, DM_VK_PICTURE_ASPECT=<w>:<h> and a DM_ROMFS_OVERLAY without a
// hud_fill/ folder (a HUD overlay already laid out for a size keeps the game's own render). nn::oe::GetDefaultDisplayResolution answers the size, in
// either operation mode, and the profile's screen_reg rows hand it to the game. The presentation reads the size here; 0x0: the mode is off.
#ifndef DM_SCREEN_RENDER_H
#define DM_SCREEN_RENDER_H
extern int g_screen_render_w, g_screen_render_h;   // loader.c; set once, before the game runs
void dm_screen_render_init(const char *main_build);   // loader.c: decides the mode from the environment and main's build (a screen_reg row for it), once (later calls keep the first answer)
#endif
