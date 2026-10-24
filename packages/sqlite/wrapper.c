/* SQLite public-domain amalgamation, built unchanged with an in-memory-only VFS. */
#include "sqlite3.c"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

/* SQLite still requires a VFS for :memory:. Disk opens deliberately fail. */
static int mem_open(sqlite3_vfs *v, const char *p, sqlite3_file *f, int flags, int *out) {
  (void)v; (void)p; (void)f; (void)flags; (void)out; return SQLITE_CANTOPEN;
}
static int mem_delete(sqlite3_vfs *v, const char *p, int sync) {
  (void)v; (void)p; (void)sync; return SQLITE_IOERR_DELETE;
}
static int mem_access(sqlite3_vfs *v, const char *p, int flags, int *out) {
  (void)v; (void)p; (void)flags; *out = 0; return SQLITE_OK;
}
static int mem_path(sqlite3_vfs *v, const char *p, int n, char *out) {
  (void)v; sqlite3_snprintf(n, out, "%s", p); return SQLITE_OK;
}
static int mem_random(sqlite3_vfs *v, int n, char *out) {
  (void)v; /* SQLite's PRNG accepts a deterministic seed for this memory-only package. */
  memset(out, 0, n); return n;
}
static int mem_sleep(sqlite3_vfs *v, int us) { (void)v; (void)us; return 0; }
static int mem_time(sqlite3_vfs *v, double *out) {
  (void)v; *out = 2440587.5; return SQLITE_OK; /* Unix epoch, explicitly deterministic. */
}
int sqlite3_os_init(void) {
  static sqlite3_vfs vfs = {.iVersion=1, .szOsFile=sizeof(sqlite3_file),
    .mxPathname=1024, .zName="wisp-memory", .xOpen=mem_open, .xDelete=mem_delete,
    .xAccess=mem_access, .xFullPathname=mem_path, .xRandomness=mem_random,
    .xSleep=mem_sleep, .xCurrentTime=mem_time};
  return sqlite3_vfs_register(&vfs, 1);
}
int sqlite3_os_end(void) { return SQLITE_OK; }

/* Preserve valid UTF-8, replacing each invalid byte with U+FFFD. This also
 * protects column names and SQLite diagnostics before the WIT string lift. */
static int utf8_width(const unsigned char *p, int n) {
  unsigned char c=p[0];
  if (c < 0x80) return 1;
  if (c >= 0xc2 && c <= 0xdf && n >= 2 && p[1] >= 0x80 && p[1] <= 0xbf) return 2;
  if (c >= 0xe0 && c <= 0xef && n >= 3 &&
      p[1] >= (c == 0xe0 ? 0xa0 : 0x80) && p[1] <= (c == 0xed ? 0x9f : 0xbf) &&
      p[2] >= 0x80 && p[2] <= 0xbf) return 3;
  if (c >= 0xf0 && c <= 0xf4 && n >= 4 &&
      p[1] >= (c == 0xf0 ? 0x90 : 0x80) && p[1] <= (c == 0xf4 ? 0x8f : 0xbf) &&
      p[2] >= 0x80 && p[2] <= 0xbf && p[3] >= 0x80 && p[3] <= 0xbf) return 4;
  return 0;
}
static void json_string(sqlite3_str *b, const unsigned char *text, int length) {
  sqlite3_str_appendchar(b, 1, '"');
  for (int i=0; i<length;) {
    unsigned char c=text[i];
    int width=utf8_width(text+i,length-i);
    if (!width) { sqlite3_str_appendall(b,"\\ufffd"); ++i; continue; }
    if (c=='"' || c=='\\') { sqlite3_str_appendchar(b,1,'\\'); sqlite3_str_appendchar(b,1,c); }
    else if (c < 32) sqlite3_str_appendf(b, "\\u%04x", c);
    else sqlite3_str_append(b,(const char *)text+i,width);
    i+=width;
  }
  sqlite3_str_appendchar(b,1,'"');
}
static void json_cstring(sqlite3_str *b, const char *text) {
  json_string(b,(const unsigned char *)text,(int)strlen(text));
}
static int row(sqlite3_str *json, sqlite3_stmt *stmt, int *count) {
  if (*count) sqlite3_str_appendchar(json,1,',');
  *count=1;
  sqlite3_str_appendchar(json,1,'{');
  for (int i=0;i<sqlite3_column_count(stmt);++i) {
    if (i) sqlite3_str_appendchar(json,1,',');
    const char *name=sqlite3_column_name(stmt,i);
    if (!name) return SQLITE_NOMEM;
    json_cstring(json,name); sqlite3_str_appendchar(json,1,':');
    int type=sqlite3_column_type(stmt,i);
    if (type == SQLITE_NULL) sqlite3_str_appendall(json,"null");
    else if (type == SQLITE_BLOB) {
      const unsigned char *bytes=sqlite3_column_blob(stmt,i);
      int length=sqlite3_column_bytes(stmt,i);
      if (!bytes && length) return SQLITE_NOMEM;
      static const char hex[]="0123456789abcdef";
      sqlite3_str_appendall(json,"{\"blob\":\"");
      for (int j=0;j<length;++j) {
        sqlite3_str_appendchar(json,1,hex[bytes[j] >> 4]);
        sqlite3_str_appendchar(json,1,hex[bytes[j] & 15]);
      }
      sqlite3_str_appendall(json,"\"}");
    } else {
      const unsigned char *text=sqlite3_column_text(stmt,i);
      if (!text) return SQLITE_NOMEM;
      int length=sqlite3_column_bytes(stmt,i);
      json_string(json,text,length);
    }
  }
  sqlite3_str_appendchar(json,1,'}');
  return sqlite3_str_errcode(json);
}
static char *execute(const char *sql, size_t length) {
  sqlite3 *db=0;
  int rc=sqlite3_open(":memory:",&db), count=0;
  sqlite3_str *json=sqlite3_str_new(db);
  const char *error=0;
  sqlite3_str_appendall(json,"{\"rows\":[");
  if (length > INT32_MAX || memchr(sql,0,length)) {
    rc=SQLITE_ERROR;
    error=length > INT32_MAX ? "SQL input exceeds 2147483647 bytes" : "SQL input contains NUL";
  }
  const char *cursor=sql, *end=sql+length;
  while (rc==SQLITE_OK && cursor<end) {
    sqlite3_stmt *stmt=0;
    const char *tail=cursor;
    rc=sqlite3_prepare_v2(db,cursor,(int)(end-cursor),&stmt,&tail);
    cursor=tail;
    if (rc==SQLITE_OK && stmt) {
      while ((rc=sqlite3_step(stmt))==SQLITE_ROW) {
        rc=row(json,stmt,&count);
        if (rc!=SQLITE_OK) break;
      }
      if (rc==SQLITE_DONE) rc=SQLITE_OK;
    }
    int finalized=sqlite3_finalize(stmt);
    if (rc==SQLITE_OK) rc=finalized;
  }
  if (rc==SQLITE_OK) sqlite3_str_appendf(json,"],\"changes\":%d}",sqlite3_total_changes(db));
  else {
    sqlite3_str_reset(json); sqlite3_str_appendall(json,"{\"error\":");
    json_cstring(json,error ? error : sqlite3_errmsg(db)); sqlite3_str_appendchar(json,1,'}');
  }
  char *answer=sqlite3_str_finish(json);
  sqlite3_close(db);
  return answer;
}

static uint32_t result[2];
static char *answer;
__attribute__((export_name("cabi_realloc")))
void *cabi_realloc(void *old, size_t old_size, size_t align, size_t size) {
  (void)align;
  if (!old_size) old=0;
  if (!size) { free(old); return 0; }
  void *p=realloc(old,size); if (!p) abort(); return p;
}
__attribute__((export_name("query")))
uint32_t query(char *sql, size_t length) {
  char *input=malloc(length+1); if (!input) abort();
  memcpy(input,sql,length); input[length]=0;
  sqlite3_free(answer); answer=execute(input,length); free(input);
  /* Empty lowered strings may use an unallocated sentinel pointer. */
  if (length) free(sql);
  if (!answer) abort();
  result[0]=(uint32_t)(uintptr_t)answer; result[1]=(uint32_t)strlen(answer);
  return (uint32_t)(uintptr_t)result;
}
__attribute__((export_name("cabi_post_query")))
void post_query(uint32_t p) { (void)p; sqlite3_free(answer); answer=0; }
__attribute__((export_name("smoke")))
int smoke(void) {
  const char *sql="CREATE TABLE t(v INTEGER); INSERT INTO t VALUES(20),(22); SELECT sum(v) AS total FROM t;";
  char *s=execute(sql,strlen(sql));
  int ok=s && strcmp(s,"{\"rows\":[{\"total\":\"42\"}],\"changes\":2}")==0;
  sqlite3_free(s); return ok ? 42 : -1;
}
