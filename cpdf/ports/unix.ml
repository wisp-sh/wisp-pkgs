(* The two Unix operations used by CPDF 2.9.2, backed by WASI clocks. *)
type tm = {
  tm_sec : int; tm_min : int; tm_hour : int; tm_mday : int; tm_mon : int;
  tm_year : int; tm_wday : int; tm_yday : int; tm_isdst : bool;
}
external time : unit -> float = "wisp_unix_time"
external localtime : float -> tm = "wisp_unix_localtime"
