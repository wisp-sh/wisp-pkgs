import jsony, std/json

type Document = object
  name: string
  values: seq[int32]
  enabled: bool
var output: string
var returnArea: array[2, uint32]
var allocations: seq[pointer]
var consumed = false

# The WASI adapter requests persistent pages before NimMain. Keep these
# outside the per-call canonical argument allocations.
proc posixMemalign(p: ptr pointer, alignment, size: csize_t): cint {.importc: "posix_memalign", header: "<stdlib.h>".}
proc adapterRealloc(old: pointer, oldSize, alignment, size: uint32): pointer {.exportc: "cabi_realloc_adapter", cdecl.} =
  if old != nil or oldSize != 0 or size != 65536: return nil
  var p: pointer
  if posixMemalign(addr p, max(16'u32, alignment).csize_t, size.csize_t) != 0: return nil
  p

proc cabiRealloc(old: pointer, oldSize, alignment, size: uint32): pointer {.exportc: "cabi_realloc", cdecl.} =
  if consumed:
    for p in allocations: dealloc(p)
    allocations.setLen(0)
    consumed = false
  if size == 0: return nil
  if size > 1024 * 1024: quit(1)
  result = alloc(size.int)
  if old != nil: copyMem(result, old, min(oldSize, size).int)
  allocations.add(result)

proc convert(address, size: uint32, typed: bool): uint32 =
  try:
    if size > 1024 * 1024: raise newException(ValueError, "input exceeds 1 MiB")
    var raw = newString(size.int)
    if size != 0: copyMem(addr raw[0], cast[pointer](address), size.int)
    if typed: output = raw.fromJson(Document).toJson()
    else: output = raw.fromJson(JsonNode).toJson()
  except CatchableError as e:
    output = "{\"error\":" & e.msg.toJson() & "}"
  returnArea = [cast[uint32](output.cstring), uint32(output.len)]
  consumed = true
  cast[uint32](addr returnArea[0])

proc roundtrip(address, size: uint32): uint32 {.exportc, cdecl.} = convert(address, size, false)
proc typedRoundtrip(address, size: uint32): uint32 {.exportc: "typed_roundtrip", cdecl, codegenDecl: "__attribute__((export_name(\"typed-roundtrip\"))) $# $#$#".} = convert(address, size, true)
