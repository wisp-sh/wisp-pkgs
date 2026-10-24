package kotlinx.collections.immutable.internal

/** JVM compatibility defaults. Upstream builders still own all storage and mutation. */
internal abstract class PortableMutableMap<K,V> : MutableMap<K,V> {
    override fun isEmpty(): Boolean = size == 0
    override fun containsValue(value: V): Boolean = entries.any { it.value == value }
    override fun putAll(from: Map<out K,V>) {
        for ((key,value) in from) put(key,value)
    }
    override fun toString(): String = entries.joinToString(prefix="{",postfix="}") {
        val key: Any? = it.key
        val value: Any? = it.value
        (if (key === this) "(this Map)" else key.toString()) + "=" +
            (if (value === this) "(this Map)" else value.toString())
    }
}
