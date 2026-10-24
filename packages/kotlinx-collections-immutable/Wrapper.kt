import org.teavm.interop.Export
import kotlinx.collections.immutable.*

private val lists = mutableListOf<PersistentList<Int>>()
private val maps = mutableListOf<PersistentMap<Int,Int>>()
private const val LIMIT = 4096
@Export(name="reset") fun reset(): Int { lists.clear(); maps.clear(); return 0 }
private fun save(v: PersistentList<Int>):Int { if(lists.size>=LIMIT)return -1;lists.add(v);return lists.lastIndex }
private fun save(v: PersistentMap<Int,Int>):Int { if(maps.size>=LIMIT)return -1;maps.add(v);return maps.lastIndex }
@Export(name="listnew") fun listnew(): Int = save(persistentListOf())
@Export(name="listadd") fun listadd(h: Int, value: Int): Int = if(h !in lists.indices) -1 else save(lists[h].add(value))
@Export(name="listset") fun listset(h: Int, index: Int, value: Int): Int = if(h !in lists.indices || index !in lists[h].indices) -1 else save(lists[h].set(index,value))
@Export(name="listget") fun listget(h: Int, index: Int): Int = if(h !in lists.indices || index !in lists[h].indices) 0 else lists[h][index]
@Export(name="listsize") fun listsize(h: Int): Int = if(h !in lists.indices) -1 else lists[h].size
@Export(name="mapnew") fun mapnew(): Int = save(persistentHashMapOf())
@Export(name="mapput") fun mapput(h: Int,key: Int,value: Int): Int = if(h !in maps.indices) -1 else save(maps[h].put(key,value))
@Export(name="mapremove") fun mapremove(h: Int,key: Int): Int = if(h !in maps.indices) -1 else save(maps[h].remove(key))
@Export(name="mapget") fun mapget(h: Int,key: Int): Int = if(h !in maps.indices) 0 else maps[h][key] ?: 0
@Export(name="maphas") fun maphas(h: Int,key: Int): Int = if(h in maps.indices && maps[h].containsKey(key)) 1 else 0
@Export(name="mapsize") fun mapsize(h: Int): Int = if(h !in maps.indices) -1 else maps[h].size
// Builders exercise the upstream mutable implementation and snapshot ownership.
@Export(name="selftest") fun selftest(): Int {
    val l=persistentListOf(20,22)
    val b=l.builder(); b.addAll((0 until 100).toList()); val snap=b.build();b[0]=99;b.removeAt(1);val changed=b.build()
    check(l == listOf(20,22) && snap.size==102 && snap[0]==20 && changed[0]==99 && changed.size==101)
    val m=persistentHashMapOf(1 to 20,2 to 22)
    val mb=m.builder(); for(i in 3..100)mb[i]=i*2;val ms=mb.build();mb[1]=99;mb.remove(2);val mc=mb.build()
    check(m[1]==20 && m.size==2 && ms[1]==20 && ms.size==100 && mc[1]==99 && !mc.containsKey(2))
    mb.putAll(mapOf(101 to 202,102 to 204))
    check(mb.containsValue(204) && !mb.isEmpty() && mb.toString().contains("101=202"))
    val ordered=persistentMapOf(9 to 90).builder()
    ordered.putAll(mapOf(10 to 100,11 to 110))
    val orderedSnapshot=ordered.build(); ordered[9]=900
    check(orderedSnapshot[9]==90 && ordered[9]==900 && ordered.containsValue(110))
    return 1
}
fun main(args: Array<String>) {
    if(args.isEmpty())return
    check(selftest()==1); println("PASS builders and immutable snapshots")
    reset();val a=listnew();val b=listadd(a,-7);val c=listset(b,0,42)
    check(listsize(a)==0 && listget(b,0)==-7 && listget(c,0)==42)
    println("PASS persistent list public API")
    val ma=mapnew();val mb=mapput(ma,-13,22);val mc=mapremove(mb,-13)
    check(mapsize(ma)==0 && mapget(mb,-13)==22 && maphas(mc,-13)==0)
    println("PASS persistent map public API")
}
