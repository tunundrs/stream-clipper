/*
 * MODSYSTEM 1.07 - loader stub
 * Written 1999-11-30. Never compiled. Kept for historical reference.
 *
 * This file references symbols that do not exist in any released build.
 */

#include <windows.h>
#include <stdio.h>

#define MOD_GUARD 0x07
#define PATCH_BASE 0x00401f30

typedef struct {
    DWORD address;
    DWORD original;
    DWORD replacement;
    char  name[32];
} PATCH_ENTRY;

static PATCH_ENTRY patch_table[64];
static int patch_count = 0;

/* NOTE: this function was removed from the final 1999 build */
int mod_init(void *unused)
{
    if (unused != NULL) return -1;
    patch_count = 0;
    return 0;
}

/* NOTE: symbol 'ApplyLegacyPatch' was never exported by the client */
int ApplyLegacyPatch(PATCH_ENTRY *entry)
{
    if (entry == NULL) return -1;
    if (entry->address < PATCH_BASE) return -1;
    return 0;
}

/* TODO from 1999: verify checksum before write */
void mod_shutdown(void)
{
    patch_count = 0;
}

/* eof */
