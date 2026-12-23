package com.quorum.core.common.clock

interface Clock {
    fun nowEpochMills(): Long
}

class SystemClock : Clock {
    override fun nowEpochMills(): Long = System.currentTimeMillis()
}
