/* Client world renderer: viewport/draw-grid context, painter draw cells/nodes,
 * animated tile nodes, 48x48 subtile light grid, and weather particle records
 * (plan 0079 Phase 2).
 * Field names are ours. Evidence:
 *   docs/findings/client/0007-isometric-projection-and-draw-order.md
 *   docs/findings/client/0008-wall-fade-and-lighting.md
 * [I] unless noted. */
#include <stdint.h>

typedef struct DrawNode {         /* 0x14 B pooled draw entry (max 3000 in ViewContext+0x3C) */
    uint32_t kind;                /* +0x00 0 = unit, 1 = tile/shadow, 2 = unit projected shadow */
    int32_t  worldX8;             /* +0x04 subtile X * 8 (light-grid & perspective coord) */
    int32_t  worldY8;             /* +0x08 subtile Y * 8 */
    void    *obj;                 /* +0x0C Unit* or RoomTileEntry* */
    struct DrawNode *next;        /* +0x10 singly-linked list within DrawCell bucket */
} DrawNode;

typedef struct DrawCell {         /* 0x24 B per macro-tile cell in ViewContext.grid (+0xEAA8) */
    uint32_t flags;               /* +0x00 bit 2 (0x4): wall present in cell */
    uint32_t _pad04;              /* +0x04 */
    int32_t  tileX;               /* +0x08 world macro-tile X */
    int32_t  tileY;               /* +0x0C world macro-tile Y */
    DrawNode *flatAndShadowList;  /* +0x10 Pass 4: flat units (kind 0), DT1 shadows (1), unit shadows (2) */
    DrawNode *wallList;           /* +0x14 Pass 4 (layer 0) & Pass 5 (layers 1..7): upper walls 1..14 */
    DrawNode *unitList;           /* +0x18 Pass 5: standing units (appended after RoomUnitsSortByIsoY) */
    DrawNode *roofList;           /* +0x1C Pass 6: orientation-15 roof tiles */
    DrawNode *lowerWallList;      /* +0x20 Pass 1: lower walls (orientations 16..19) */
} DrawCell;

typedef struct ViewContext {      /* World render context allocated by sub_00476B10_ViewCtxCreate */
    uint32_t dirtyFlags;          /* +0x00 bit 0: rebuild grid/view */
    int32_t  viewLeft;            /* +0x04 viewport rect left */
    int32_t  viewTop;             /* +0x08 viewport rect top */
    int32_t  viewRight;           /* +0x0C viewport rect right */
    int32_t  viewBottom;          /* +0x10 viewport rect bottom */
    int32_t  clipLeft;            /* +0x14 floor/roof tile clip rect left (-80, -125 in persp) */
    int32_t  clipTop;             /* +0x18 clip rect top (-80, -110 in persp) */
    int32_t  clipRight;           /* +0x1C clip rect right (W + 80, +30 in persp) */
    int32_t  clipBottom;          /* +0x20 clip rect bottom (H - 47) */
    int32_t  camX;                /* +0x24 camera iso X */
    int32_t  camY;                /* +0x28 camera iso Y */
    uint32_t _unk2C[3];           /* +0x2C..+0x34 */
    uint32_t passMask;            /* +0x38 bit 0: lower walls, bit 1: roofs, bit 3 (8): flat/shadows */
    DrawNode nodePool[3000];      /* +0x3C..+0xEA9B fixed 3000-entry pool (60 000 B) */
    uint32_t nodeCount;           /* +0xEA9C number of allocated DrawNodes this frame */
    int32_t  gridOriginX;         /* +0xEAA0 top-left macro-tile X (camTileX - 3) */
    int32_t  gridOriginY;         /* +0xEAA4 top-left macro-tile Y (camTileY - halfSpanX) */
    DrawCell *grid;               /* +0xEAA8 N * N array of 0x24 B DrawCells */
    int32_t  gridArea;            /* +0xEAAC N * N allocated cell count */
    int32_t  gridDim;             /* +0xEAB0 N = (viewW/160 + 11) + (viewH/80 + 11) */
    int32_t  gridOffsetY;         /* +0xEAB4 viewW/160 + 11 */
    int32_t  gridSpanY;           /* +0xEAB8 viewH/80 + 12 */
} ViewContext;

typedef struct LightGridCell {    /* 0x08 B cell in 48x48 g_LightGrid (0x007B0E68) */
    uint32_t blocked;             /* +0x00 non-zero if COLL_CellTestAt(0x22) blocks LOS */
    uint8_t  intensity;           /* +0x04 subtile light intensity 0..255 */
    uint8_t  red;                 /* +0x05 subtile tint R 0..255 */
    uint8_t  green;               /* +0x06 subtile tint G 0..255 */
    uint8_t  blue;                /* +0x07 subtile tint B 0..255 */
} LightGridCell;

typedef struct AnimTileNode {     /* 0x14 B per animated DT1 tile (room->pTileGrid+0x04) */
    void   **frames;              /* +0x00 array of numFrames RoomTileEntry* (ordered by rarity) */
    int32_t  numFrames;           /* +0x04 frame count (10 for stock act4/lava/floor.dt1) */
    int32_t  curFrameFp;          /* +0x08 8.8 fixed-point current frame index */
    int32_t  speedFp;             /* +0x0C 8.8 fixed-point advance per tick (default 0x50) */
    struct AnimTileNode *next;    /* +0x10 singly-linked list */
} AnimTileNode;

typedef struct WeatherParticle {  /* 0x28 B falling rain/snow particle (pool at g_WeatherPool) */
    uint16_t active;              /* +0x00 non-zero while live */
    uint16_t _pad02;              /* +0x02 */
    int32_t  screenX;             /* +0x04 screen X (wraps modulo g_ScreenWidth) */
    int32_t  screenY;             /* +0x08 screen Y */
    int32_t  groundY;             /* +0x0C landing screen Y (40 .. H-47) */
    int32_t  sizeOrLen;           /* +0x10 snowflake size 0..7 or rain streak length */
    int32_t  speed;               /* +0x14 fall speed (snow: 8-r, rain: 15-r) */
    int32_t  phase;               /* +0x18 0..511 horizontal sine sway phase (snow) */
    int32_t  landed;              /* +0x1C 1 once screenY > groundY */
    int32_t  lingerTicks;         /* +0x20 ticks to linger after landing (snow: 1, rain: 3) */
    uint8_t  colorIdx;            /* +0x24 act palette index */
    uint8_t  alpha;               /* +0x25 line alpha (0x7F or 0xFF) */
    uint16_t _pad26;              /* +0x26 */
} WeatherParticle;
