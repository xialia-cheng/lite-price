package com.example.data.security

import android.content.Context
import com.example.data.model.LocalRelayKey
import java.time.LocalDate
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

interface LocalRelayKeyStore {
    fun observeKeys(): Flow<List<LocalRelayKey>>
    suspend fun addKey(siteName: String, rawKey: String): Result<LocalRelayKey>
    suspend fun updateKey(id: String, siteName: String, newRawKey: String?): Result<Unit>
    suspend fun deleteKey(id: String): Result<Unit>
    fun maskKey(rawKey: String): String
}

/** Only masked projections survive an operation in memory. No raw material is published. */
class AndroidLocalRelayKeyStore internal constructor(
    private val vault: EncryptedTextStore,
    private val io: CoroutineDispatcher = Dispatchers.IO,
) : LocalRelayKeyStore {
    constructor(context: Context) : this(EncryptedTextStore(context.applicationContext, "relay-keys"))

    // Deliberately not a data class: generated toString() would include the secret.
    @Serializable
    private class Entry(
        val id: String,
        val site: String,
        val secret: String,
        val date: String,
    )

    private val mutex = Mutex()
    private val visible = MutableStateFlow<List<LocalRelayKey>?>(null)

    override fun observeKeys(): Flow<List<LocalRelayKey>> = flow {
        withContext(io) {
            mutex.withLock {
                if (visible.value == null) visible.value = load().map { it.masked() }
            }
        }
        emitAll(visible.filterNotNull())
    }

    private fun load(): MutableList<Entry> {
        val encoded = vault.read() ?: return mutableListOf()
        return try {
            Json.decodeFromString<List<Entry>>(encoded).toMutableList()
        } catch (_: Exception) {
            // Serializer diagnostics can include the original input.
            throw IllegalStateException("本地密钥记录无法读取，原数据已保留")
        }
    }

    private fun Entry.masked() = LocalRelayKey(
        id = id, siteName = site, maskedKey = maskKey(secret), createdAt = date,
    )

    private suspend fun <T> edit(change: (MutableList<Entry>) -> T): Result<T> = withContext(io) {
        try {
            mutex.withLock {
                val rows = load()
                val result = change(rows)
                require(rows.none { row -> rows.any { it.secret in row.site } }) {
                    "请勿在中转站名称中填写密钥"
                }
                val content = if (rows.isEmpty()) null else Json.encodeToString(rows.toList())
                vault.write(content)
                visible.value = rows.map { it.masked() }
                Result.success(result)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: IllegalArgumentException) {
            Result.failure(e)
        } catch (_: Exception) {
            Result.failure(IllegalStateException("本地密钥操作失败，原数据已保留"))
        }
    }

    override suspend fun addKey(siteName: String, rawKey: String): Result<LocalRelayKey> = edit { rows ->
        val name = siteName.trim()
        val secret = rawKey.trim()
        require(name.isNotEmpty()) { "请输入中转站名称" }
        require(secret.length >= 8) { "API Key 长度过短，请检查后重试" }
        val entry = Entry(UUID.randomUUID().toString(), name, secret, LocalDate.now().toString())
        rows.add(0, entry)
        entry.masked()
    }

    override suspend fun updateKey(id: String, siteName: String, newRawKey: String?): Result<Unit> = edit { rows ->
        val at = rows.indexOfFirst { it.id == id }
        require(at >= 0) { "找不到这条密钥记录" }
        val previous = rows[at]
        val name = siteName.trim()
        val secret = newRawKey?.trim()?.takeIf { it.isNotEmpty() } ?: previous.secret
        require(name.isNotEmpty()) { "请输入中转站名称" }
        require(previous.secret !in name) { "请勿在中转站名称中填写密钥" }
        require(secret.length >= 8) { "新 API Key 长度过短" }
        rows[at] = Entry(id, name, secret, previous.date)
    }

    override suspend fun deleteKey(id: String): Result<Unit> = edit { rows ->
        require(rows.removeAll { it.id == id }) { "找不到这条密钥记录" }
    }

    override fun maskKey(rawKey: String): String {
        val key = rawKey.trim()
        return when {
            key.length < 8 -> "••••"
            key.length < 15 -> key.take(3) + "••••" + key.takeLast(2)
            else -> key.take(6) + "••••" + key.takeLast(4)
        }
    }
}
