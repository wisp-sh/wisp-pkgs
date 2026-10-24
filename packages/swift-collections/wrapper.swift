import DequeModule
import OrderedCollections

var deque = Deque<Int32>()
var dictionary = OrderedDictionary<Int32, Int32>()
let missing: Int64 = -9223372036854775808

@_expose(wasm, "reset") @_cdecl("reset")
public func reset() { deque.removeAll(); dictionary.removeAll() }
@_expose(wasm, "deque-push-back") @_cdecl("deque_push_back")
public func dequePushBack(_ value: Int32) -> UInt32 { deque.append(value); return UInt32(deque.count) }
@_expose(wasm, "deque-push-front") @_cdecl("deque_push_front")
public func dequePushFront(_ value: Int32) -> UInt32 { deque.prepend(value); return UInt32(deque.count) }
@_expose(wasm, "deque-pop-front") @_cdecl("deque_pop_front")
public func dequePopFront() -> Int64 { deque.popFirst().map(Int64.init) ?? missing }
@_expose(wasm, "deque-pop-back") @_cdecl("deque_pop_back")
public func dequePopBack() -> Int64 { deque.popLast().map(Int64.init) ?? missing }
@_expose(wasm, "deque-count") @_cdecl("deque_count")
public func dequeCount() -> UInt32 { UInt32(deque.count) }
@_expose(wasm, "deque-get") @_cdecl("deque_get")
public func dequeGet(_ index: UInt32) -> Int64 { Int(index) < deque.count ? Int64(deque[Int(index)]) : missing }
@_expose(wasm, "dict-set") @_cdecl("dict_set")
public func dictSet(_ key: Int32, _ value: Int32) -> Int64 { dictionary.updateValue(value, forKey: key).map(Int64.init) ?? missing }
@_expose(wasm, "dict-get") @_cdecl("dict_get")
public func dictGet(_ key: Int32) -> Int64 { dictionary[key].map(Int64.init) ?? missing }
@_expose(wasm, "dict-remove") @_cdecl("dict_remove")
public func dictRemove(_ key: Int32) -> Int64 { dictionary.removeValue(forKey: key).map(Int64.init) ?? missing }
@_expose(wasm, "dict-count") @_cdecl("dict_count")
public func dictCount() -> UInt32 { UInt32(dictionary.count) }
@_expose(wasm, "dict-key-at") @_cdecl("dict_key_at")
public func dictKeyAt(_ index: UInt32) -> Int64 { Int(index) < dictionary.count ? Int64(dictionary.keys[Int(index)]) : missing }
@_expose(wasm, "copy-check") @_cdecl("copy_check")
public func copyCheck(_ value: Int32) -> UInt32 {
  var dc = deque; dc.append(value)
  var od = dictionary; od[value] = value
  return dc.count == deque.count + 1 && dc.last == value && od[value] == value && deque.count + 1 == dc.count ? 1 : 0
}
