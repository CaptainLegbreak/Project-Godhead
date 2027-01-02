/* Small entry point around libopengrn's Oodle1 decoder (MPL-2.0, https://github.com/arves100/opengr2, not included here).
 * Build:  gcc -O3 -fPIC -shared -I<opengr2>/libopengrn -o liboodle1.so oodle1_wrap.c <opengr2>/libopengrn/oodle1.c
 * then set OODLE1_LIB to the result. */
#include "oodle1.h"
#include <string.h>
int oodle1(uint8_t *src, uint32_t n, uint8_t *dst, uint32_t dn, uint32_t s0, uint32_t s1) {
    TParameter p[3]; memcpy(p, src, sizeof p);
    TDecoder d; Decoder_Init(&d, src + sizeof p);
    uint32_t stop[3] = {s0, s1, dn}; uint8_t *q = dst;
    for (int i = 0; i < 3; i++) {
        TDictionary D; Dictionary_Init(&D, &p[i]);
        while ((uint32_t)(q - dst) < stop[i]) q += Dictionary_Decompress_Block(&D, &d, q);
        Dictionary_Free(&D);
    }
    return q - dst;
}
