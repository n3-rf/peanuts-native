// PEANUTS: loader.c's online hook (pn_force_lookup, dm/peanuts/net, PLAT_ANDROID only) for a host test that builds loader.c without the online host:
// it answers no online hook, as the host does while PN_ONLINE is not set
#include <stddef.h>
#include <stdint.h>
void *pn_force_lookup(const char *name);
void *pn_force_lookup(const char *name) { (void)name; return NULL; }
int plat_mem_read(uint64_t a, void *o, size_t n) { (void)a; (void)o; (void)n; return -1; }   // PEANUTS(personal build fold33): loader.c's HUD names (hud_anchor.h) read guest memory
