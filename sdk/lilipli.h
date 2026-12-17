#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
// 40..75 cm, waist 68..90 cm or 0 for reference, 0 soft or 1 firm.
// Copy before the next call on this thread. Never free. NULL on invalid input.
const char *lilipli_skirt_json(uint32_t cm, uint32_t waist, uint32_t firm);
const char *lilipli_draft_json(uint32_t cm, uint32_t waist, uint32_t firm, uint32_t flare);
size_t lilipli_json_len(void);
#ifdef __cplusplus
}
#endif
