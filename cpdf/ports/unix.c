#include <time.h>
#include <caml/mlvalues.h>
#include <caml/alloc.h>
#include <caml/fail.h>

CAMLprim value wisp_unix_time(value unit) {
  return caml_copy_double((double)time(NULL));
}

CAMLprim value wisp_unix_localtime(value seconds) {
  time_t clock = (time_t)Double_val(seconds);
  struct tm *tm = localtime(&clock);
  if (!tm) caml_failwith("WASI localtime failed");
  value result = caml_alloc_small(9, 0);
  Field(result, 0) = Val_int(tm->tm_sec);
  Field(result, 1) = Val_int(tm->tm_min);
  Field(result, 2) = Val_int(tm->tm_hour);
  Field(result, 3) = Val_int(tm->tm_mday);
  Field(result, 4) = Val_int(tm->tm_mon);
  Field(result, 5) = Val_int(tm->tm_year);
  Field(result, 6) = Val_int(tm->tm_wday);
  Field(result, 7) = Val_int(tm->tm_yday);
  Field(result, 8) = Val_bool(tm->tm_isdst > 0);
  return result;
}
