#include "qrcodegen.c"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// Canonical ABI indirect result: variant discriminant, string pointer, length.
static uint32_t result[3];
static char *answer;

__attribute__((export_name("cabi_realloc")))
void *cabi_realloc(void *old, size_t old_size, size_t align, size_t size) {
    (void)align;
    if (!old_size) old = NULL;
    if (!size) { free(old); return NULL; }
    void *p = realloc(old, size);
    if (!p) abort();
    return p;
}

static uint32_t finish(char *data, size_t length, uint32_t error) {
    free(answer);
    answer = data;
    result[0] = error;
    result[1] = (uint32_t)(uintptr_t)data;
    result[2] = (uint32_t)length;
    return (uint32_t)(uintptr_t)result;
}

static uint32_t fail(const char *message) {
    size_t length = strlen(message);
    char *data = malloc(length + 1);
    if (!data) abort();
    memcpy(data, message, length + 1);
    return finish(data, length, 1);
}

__attribute__((export_name("generate-svg")))
uint32_t generate_svg(char *text, size_t length, uint32_t level, uint32_t border) {
    const char *error = NULL;
    if (level > 3) error = "invalid ECC level";
    else if (border > 32) error = "quiet-zone must be at most 32 modules";
    else if (length > 7089) error = "text does not fit a QR code";
    else if (memchr(text, 0, length)) error = "text must not contain NUL";
    if (error) { if (length) free(text); return fail(error); }

    // Upstream encodeText requires NUL termination. The canonical ABI supplies
    // only the exact UTF-8 bytes, so add our own terminator after validating.
    char *terminated = malloc(length + 1);
    if (!terminated) abort();
    if (length) memcpy(terminated, text, length);
    terminated[length] = 0;
    if (length) free(text);
    uint8_t temp[qrcodegen_BUFFER_LEN_MAX], qr[qrcodegen_BUFFER_LEN_MAX];
    bool ok = qrcodegen_encodeText(terminated, temp, qr, (enum qrcodegen_Ecc)level,
        qrcodegen_VERSION_MIN, qrcodegen_VERSION_MAX, qrcodegen_Mask_AUTO, false);
    free(terminated);
    if (!ok) return fail("text does not fit a QR code");

    int size = qrcodegen_getSize(qr);
    unsigned extent = (unsigned)size + 2 * border;
    // Each module command is at most 18 bytes at the allowed coordinates.
    // Bound the allocation using the full square, including light modules.
    size_t capacity = (size_t)size * size * 24 + 512;
    char *svg = malloc(capacity);
    if (!svg) abort();
    size_t used = (size_t)snprintf(svg, capacity,
        "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 %u %u\" shape-rendering=\"crispEdges\">"
        "<rect width=\"100%%\" height=\"100%%\" fill=\"white\"/><path d=\"", extent, extent);
    for (int y = 0; y < size; y++) {
        for (int x = 0; x < size; x++) {
            if (qrcodegen_getModule(qr, x, y)) {
                int count = snprintf(svg + used, capacity - used, "M%u,%uh1v1h-1z",
                    (unsigned)x + border, (unsigned)y + border);
                if (count < 0 || (size_t)count >= capacity - used) abort();
                used += (size_t)count;
            }
        }
    }
    const char *tail = "\" fill=\"black\"/></svg>";
    size_t tail_length = strlen(tail);
    if (used + tail_length >= capacity) abort();
    memcpy(svg + used, tail, tail_length + 1);
    return finish(svg, used + tail_length, 0);
}

__attribute__((export_name("cabi_post_generate-svg")))
void post_generate_svg(uint32_t pointer) {
    (void)pointer;
    free(answer);
    answer = NULL;
}

__attribute__((export_name("smoke")))
int smoke(void) {
    uint8_t temp[qrcodegen_BUFFER_LEN_MAX], qr[qrcodegen_BUFFER_LEN_MAX];
    if (!qrcodegen_encodeText("HELLO WORLD", temp, qr, qrcodegen_Ecc_MEDIUM,
        1, 40, qrcodegen_Mask_AUTO, false)) return -1;
    return qrcodegen_getSize(qr) == 21 && qrcodegen_getModule(qr, 0, 0) ? 42 : -2;
}
