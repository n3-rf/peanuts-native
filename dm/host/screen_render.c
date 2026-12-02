// PEANUTS(personal build fold13y): screen render (DM_SCREEN_RENDER=1). The size of the image the game renders into, the screen's shape within the pixel budget
// (aspect_plan.h asp_render_size), set once by the loader before the modules are mapped and never changed while the game runs; 0 0: off. Read by loader.c (the
// aspect rows' and the cameras' shape, nxhost_aspect_set) and vka_present.c (the picture at the image's own shape). Here, alone, so every host and the unit
// tests that build loader.c link them
int g_screen_render_w, g_screen_render_h;
