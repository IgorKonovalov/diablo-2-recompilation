/* Client visuals: COF cache/descriptors, .pl2 palette pointer table, monster palshift records,
 * and Overlay node / UnitGfxData structs (plan 0078 Phase 2a & 2b).
 * Field names are ours. Evidence:
 *   docs/findings/client/0002-cof-compositing-and-palettes.md
 *   docs/findings/client/0003-overlays.md
 * [I] unless noted. */
#include <stdint.h>

typedef struct CofCacheEntry {    /* 0x18 B header in bundle, 0x1C B allocated for loose .cof */
    struct CofCacheEntry *next;   /* +0x00 hash bucket chain link */
    uint32_t flags;               /* +0x04 bit 0: heap-allocated loose .cof (freed on act unload) */
    uint32_t size;                /* +0x08 COF byte size */
    char     name[8];             /* +0x0C lower-case 7-char COF stem + NUL */
    void    *cofData;             /* +0x14 pointer to parsed COF bytes */
} CofCacheEntry;

typedef struct CofCache {         /* 0x80C B (g_ClientCofCache @ 0x007A78F0, g_CharCofCache @ 0x007A8100) */
    uint32_t loaded;              /* +0x00 non-zero once bundle loaded */
    void    *bundleBuf;           /* +0x04 FILE_LoadWhole buffer of cmncof_a*.d2 */
    uint32_t bundleSize;          /* +0x08 byte size of bundleBuf */
    CofCacheEntry *buckets[512];  /* +0x0C 9-bit folded hash buckets (0x0046DB90) */
} CofCache;

typedef struct UnitCofNode {      /* 0x14 B entry in UnitGfxData.cofList (+0x28) */
    int32_t  mode;                /* +0x00 unit mode */
    uint32_t wclass;              /* +0x04 4-char weapon class token */
    CofCacheEntry *entry;         /* +0x08 pointer to cache entry (cofData at +0x14) */
    uint32_t _unk0C;              /* +0x0C */
    struct UnitCofNode *next;     /* +0x10 singly-linked list */
} UnitCofNode;

typedef struct LightNode {        /* 0x34 B client light source (0x00474160, list head 0x007B5668) */
    int32_t  unitType;            /* +0x00 */
    int32_t  unitId;              /* +0x04 */
    uint8_t  isClientOnly;        /* +0x08 (unit->flags1 >> 21) & 1 */
    uint8_t  _pad09[3];
    int32_t  lightType;           /* +0x0C (2 allocates extra +0x30 buffer) */
    int32_t  subtileX;            /* +0x10 (unitX >> 13) + 4 */
    int32_t  subtileY;            /* +0x14 (unitY >> 13) + 4 */
    int32_t  curRadius;           /* +0x18 radius * 8 */
    int32_t  targetRadius;        /* +0x1C radius * 8 (updated by 0x00474290) */
    int32_t  _unk20;              /* +0x20 */
    uint8_t  intensity;           /* +0x24 0xFF */
    uint8_t  red;                 /* +0x25 */
    uint8_t  green;               /* +0x26 */
    uint8_t  blue;                /* +0x27 */
    struct LightNode *next;       /* +0x28 global light list */
    uint32_t _unk2C;              /* +0x2C */
    void    *extraBuf;            /* +0x30 */
} LightNode;

typedef struct OverlayNode {      /* 0xA8 B runtime overlay attached to UnitGfxData.overlayList (+0x2C) */
    int32_t  mode;                /* +0x00 lifecycle mode 0..9 (0x00470390 / 0x00470C30) */
    int32_t  overlayId;           /* +0x04 Overlay.txt row index */
    int32_t  param1;              /* +0x08 mode-dependent: mode id / countdown / active / next1 / cycle ticks */
    int32_t  param2;              /* +0x0C next overlay 2 (modes 4, 9) */
    int32_t  param3;              /* +0x10 state id (mode 9) */
    int32_t  animRate;            /* +0x14 8.8 fixed-point frame delta: (Overlay.AnimRate << 4) + jitter */
    int32_t  frameFp;             /* +0x18 8.8 fixed-point current frame (drawn frame = frameFp >> 8) */
    int32_t  maxFrameFp;          /* +0x1C 8.8 fixed-point frame count (cel frames << 8 from 0x004DBE20) */
    int32_t  xOffset;             /* +0x20 Overlay.Xoffset */
    int32_t  yOffset;             /* +0x24 Overlay.Yoffset + Height1..4 (or +0x4B for unit height -1) */
    int32_t  loopWaitMs;          /* +0x28 Overlay.LoopWaitTime (ms, mode 6) */
    uint32_t lastTickMs;          /* +0x2C GetTickCount() guard against double-tick in same ms */
    uint32_t waitStartMs;         /* +0x30 GetTickCount() when mode-6 wait started */
    uint32_t preDraw;             /* +0x34 Overlay.PreDraw (1 = before unit, 0 = after unit) */
    int32_t  stateId;             /* +0x38 States.txt row index (mode 8) */
    int32_t  isShowing;           /* +0x3C non-zero while active in mode-8 state-overlay rotation */
    LightNode *light;             /* +0x40 optional LightNode when Overlay.Radius != 0 */
    uint8_t  _unk44[0x60];        /* +0x44..+0xA3 unused / zeroed */
    struct OverlayNode *next;     /* +0xA4 next overlay in UnitGfxData.overlayList */
} OverlayNode;

typedef struct UnitGfxData {      /* unit+0x54 (client per-unit graphics state) */
    uint8_t  modeLoaded[0x28];    /* +0x00 20 x 2-byte per-mode COF-loaded flags */
    UnitCofNode *cofList;         /* +0x28 cached COFs per (mode, wclass) */
    OverlayNode *overlayList;     /* +0x2C active OverlayNode singly-linked list */
    uint32_t _unk30;              /* +0x30 */
    int32_t  basePalShift;        /* +0x34 base monster palshift index (0x0046F1C0) */
    int32_t  activePalShift;      /* +0x38 active monster palshift index (0x0046F220 / 0x0046F250) */
} UnitGfxData;

typedef struct MonPalShiftRecord {/* 0x1008 B per-monster-class palshift.dat record (0x00477170) */
    int32_t  classId;             /* +0x000 MonStats row index */
    uint8_t  rawMaps[8][256];     /* +0x004 2 048 B read from monsters/<tok>/cof/palshift.dat */
    uint8_t  greenMaps[8][256];   /* +0x804 2 048 B greenblood-overlaid copy when MonStats2.localBlood == 2 */
    struct MonPalShiftRecord *next; /* +0x1004 linked list head g_MonPalShiftList @ 0x007B957C */
} MonPalShiftRecord;

typedef struct Pl2TableSet {      /* 0x120 B = 72 pointers passed to driver (g_pPl2Tables @ 0x007C9150) */
    uint8_t *alpha75;             /* +0x000 [0]  pl2 + 0x03500 (75% src + 25% dst; draw mode 2 & shadows) */
    uint8_t *alpha50;             /* +0x004 [1]  pl2 + 0x13500 (50% src + 50% dst; draw mode 1) */
    uint8_t *alpha25;             /* +0x008 [2]  pl2 + 0x23500 (25% src + 75% dst; draw mode 0) */
    uint8_t *lightLevels[32];     /* +0x00C [3..34]  pl2 + 0x00400 + k*0x100 (light >> 3) */
    uint8_t *invColorVars[16];    /* +0x08C [35..50] pl2 + 0x02400 + k*0x100 */
    uint8_t *selectedShiftPl2;    /* +0x0CC [51] pl2 + 0x03400 */
    uint8_t *textShifts[13];      /* +0x0D0 [52..64] pl2 + 0x6B627 + k*0x100 */
    uint8_t *additiveBlend;       /* +0x104 [65] pl2 + 0x33500 (draw mode 3) */
    uint8_t *multBlend;           /* +0x108 [66] pl2 + 0x43500 (draw mode 4) */
    uint8_t *extraBlend;          /* +0x10C [67] pl2 + 0x5B500 (draw mode 6) */
    uint8_t *darkenedShift;       /* +0x110 [68] pl2 + 0x6B500 */
    uint8_t *textColors;          /* +0x114 [69] pl2 + 0x6B600 (13 x 3 RGB) */
    uint8_t *hoverHighlight;      /* +0x118 [70] runtime 1.70x brightened remap (0x007D6368; draw mode 7) */
    uint8_t *redOnlyShift;        /* +0x11C [71] runtime (R,0,0) remap (0x0081E568) */
} Pl2TableSet;

typedef struct GfxCelDesc {       /* 0x48 B cel draw descriptor built by sub_004DB7B0_GfxDescFromUnit */
    int32_t  frame;               /* +0x00 current animation frame */
    uint8_t  flags;               /* +0x04 bit 1: overlay/flat cel; bit 3: local player */
    uint8_t  component;           /* +0x05 Composit row 0..15 */
    uint8_t  _pad06[2];
    int32_t  unitType;            /* +0x08 0..4, 6 = overlay */
    int32_t  unitClass;           /* +0x0C class id / monster id / object id */
    int32_t  unitMode;            /* +0x10 animation mode */
    int32_t  overlayId;           /* +0x14 Overlay.txt row index (when unitType == 6) */
    uint32_t unitToken;           /* +0x18 4-char unit token */
    uint32_t compToken;           /* +0x1C 4-char layer token from Composit.txt */
    uint32_t partToken;           /* +0x20 4-char part code (lit/med/hvy/item/compcode) */
    uint32_t modeToken;           /* +0x24 4-char mode token */
    uint32_t wclassToken;         /* +0x28 4-char weapon class token */
    const char *celName;          /* +0x2C filename stem (overlays/missiles/items) */
    int32_t  celFrames;           /* +0x30 filled by cel loader (0x006001F0): frame count */
    void    *celHeader;           /* +0x34 loaded DC6/DCC header */
    void    *celFrameData;        /* +0x3C loaded frame cell pointer */
    int32_t  direction;           /* +0x40 facing / direction index */
    uint32_t _unk44;              /* +0x44 */
} GfxCelDesc;
