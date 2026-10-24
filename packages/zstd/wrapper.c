/* The build prepends the upstream combined common/compress/decompress library. */
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

#define INPUT_LIMIT (8u * 1024u * 1024u)
#define FRAME_LIMIT (9u * 1024u * 1024u)
#define WORKSPACE_LIMIT (64u * 1024u * 1024u)

typedef union { max_align_t alignment; size_t bytes; } allocation_header;
typedef struct { size_t used; int exhausted; } budget;

static void *bounded_alloc(void *opaque, size_t size) {
  budget *b = opaque;
  if (size > WORKSPACE_LIMIT - b->used || size > SIZE_MAX - sizeof(allocation_header)) {
    b->exhausted = 1; return NULL;
  }
  allocation_header *p = malloc(sizeof(*p) + size);
  if (!p) { b->exhausted = 1; return NULL; }
  p->bytes = size; b->used += size;
  return p + 1;
}
static void bounded_free(void *opaque, void *pointer) {
  if (!pointer) return;
  budget *b = opaque;
  allocation_header *p = (allocation_header *)pointer - 1;
  b->used -= p->bytes; free(p);
}

/* Both result arms have the same canonical layout: tag, pointer, length. */
static uint32_t result[3];
static void *answer;
static uint32_t finish(void *bytes, size_t length, uint32_t tag) {
  answer = bytes;
  result[0] = tag;
  result[1] = (uint32_t)(uintptr_t)bytes;
  result[2] = (uint32_t)length;
  return (uint32_t)(uintptr_t)result;
}
static uint32_t failure(const char *message) {
  size_t length = strlen(message);
  char *copy = malloc(length);
  if (!copy) abort();
  memcpy(copy, message, length);
  return finish(copy, length, 1);
}
static uint32_t codec_failure(size_t error, const budget *b) {
  return failure(b->exhausted ? "codec workspace exceeds 64 MiB or allocation failed" : ZSTD_getErrorName(error));
}

__attribute__((export_name("cabi_realloc")))
void *cabi_realloc(void *old, size_t old_size, size_t align, size_t size) {
  (void)align;
  if (!old_size) old = NULL;
  if (!size) { free(old); return NULL; }
  void *p = realloc(old, size);
  if (!p) abort();
  return p;
}

__attribute__((export_name("compress")))
uint32_t compress_bytes(uint8_t *data, size_t length, int32_t level) {
  free(answer); answer = NULL;
  const char *error = NULL;
  if (length > INPUT_LIMIT) error = "input exceeds 8 MiB";
  else if (level < -5 || level > 19) error = "level must be between -5 and 19";
  if (error) { if (length) free(data); return failure(error); }
  size_t capacity = ZSTD_compressBound(length);
  void *output = malloc(capacity);
  if (!output) { if (length) free(data); return failure("output allocation failed"); }
  budget b = {0};
  ZSTD_customMem memory = {bounded_alloc, bounded_free, &b};
  ZSTD_CCtx *ctx = ZSTD_createCCtx_advanced(memory);
  if (!ctx) { free(output); if (length) free(data); return failure("codec workspace allocation failed"); }
  size_t count = ZSTD_compressCCtx(ctx, output, capacity, data, length, level);
  ZSTD_freeCCtx(ctx);
  if (length) free(data);
  if (ZSTD_isError(count)) { free(output); return codec_failure(count, &b); }
  return finish(output, count, 0);
}

__attribute__((export_name("decompress")))
uint32_t decompress_bytes(uint8_t *data, size_t length, uint32_t maximum) {
  free(answer); answer = NULL;
  const char *error = NULL;
  if (length > FRAME_LIMIT) error = "frame exceeds 9 MiB";
  else if (maximum > INPUT_LIMIT) error = "max-output exceeds 8 MiB";
  else if (length < 4 || data[0] != 0x28 || data[1] != 0xb5 || data[2] != 0x2f || data[3] != 0xfd)
    error = "expected one standard Zstandard frame";
  if (error) { if (length) free(data); return failure(error); }
  size_t frame_size = ZSTD_findFrameCompressedSize(data, length);
  if (ZSTD_isError(frame_size)) { free(data); return failure(ZSTD_getErrorName(frame_size)); }
  if (frame_size != length) { free(data); return failure("expected exactly one frame with no trailing bytes"); }
  unsigned long long content_size = ZSTD_getFrameContentSize(data, length);
  if (content_size == ZSTD_CONTENTSIZE_ERROR) { free(data); return failure("invalid frame header"); }
  if (content_size != ZSTD_CONTENTSIZE_UNKNOWN && content_size > maximum) {
    free(data); return failure("decoded content exceeds max-output");
  }
  size_t capacity = content_size == ZSTD_CONTENTSIZE_UNKNOWN ? maximum : (size_t)content_size;
  void *output = malloc(capacity ? capacity : 1);
  if (!output) { free(data); return failure("output allocation failed"); }
  budget b = {0};
  ZSTD_customMem memory = {bounded_alloc, bounded_free, &b};
  ZSTD_DCtx *ctx = ZSTD_createDCtx_advanced(memory);
  if (!ctx) { free(data); free(output); return failure("codec workspace allocation failed"); }
  size_t count = ZSTD_decompressDCtx(ctx, output, capacity, data, length);
  ZSTD_freeDCtx(ctx); free(data);
  if (ZSTD_isError(count)) { free(output); return codec_failure(count, &b); }
  return finish(output, count, 0);
}

__attribute__((export_name("cabi_post_compress")))
void post_compress(uint32_t pointer) { (void)pointer; free(answer); answer = NULL; }
__attribute__((export_name("cabi_post_decompress")))
void post_decompress(uint32_t pointer) { (void)pointer; free(answer); answer = NULL; }
