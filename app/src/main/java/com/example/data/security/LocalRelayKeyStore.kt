package com.example.data.security

import com.example.data.model.LocalRelayKey
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Base64
import java.util.UUID

interface LocalRelayKeyStore {
    fun observeKeys(): Flow<List<LocalRelayKey>>
    suspend fun addKey(siteName: String, rawKey: String): Result<LocalRelayKey>
    suspend fun updateKey(id: String, siteName: String, newRawKey: String?): Result<Unit>
    suspend fun deleteKey(id: String): Result<Unit>
    fun maskKey(rawKey: String): String
}

/**
 * Local encrypted key store abstraction.
 * In production, replace with EncryptedSharedPreferences backed by Android Keystore.
 * Current skeleton provides in-memory encrypted obfuscation with exception-safe fallback
 * and ensures raw keys are never exposed back to UI state.
 */
class InMemoryEncryptedLocalRelayKeyStore : LocalRelayKeyStore {

    private val encryptedVault = LinkedHashMap<String, String>()
    private val dateFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd")

    private val initialKeys = listOf(
        LocalRelayKey(
            id = "key-01",
            siteName = "星尘中转站 (Stardust API)",
            maskedKey = maskKey("sk-stardust9182736455a1b2c3d4"),
            createdAt = "2026-11-18",
        ),
        LocalRelayKey(
            id = "key-02",
            siteName = "极光算力聚合",
            maskedKey = maskKey("sk-aurora776655443399ef12"),
            createdAt = "2026-12-02",
        ),
    )

    private val _keys = MutableStateFlow(initialKeys)

    init {
        encryptedVault["key-01"] = safeEncrypt("sk-stardust9182736455a1b2c3d4")
        encryptedVault["key-02"] = safeEncrypt("sk-aurora776655443399ef12")
    }

    override fun observeKeys(): Flow<List<LocalRelayKey>> = _keys.asStateFlow()

    override suspend fun addKey(siteName: String, rawKey: String): Result<LocalRelayKey> =
        runCatching {
            val cleanName = siteName.trim()
            val cleanKey = rawKey.trim()
            require(cleanName.isNotEmpty()) { "请输入中转站名称" }
            require(cleanKey.length >= 8) { "API Key 长度过短，请检查后重试" }

            val id = "key-${UUID.randomUUID().toString().take(8)}"
            encryptedVault[id] = safeEncrypt(cleanKey)
            val entry = LocalRelayKey(
                id = id,
                siteName = cleanName,
                maskedKey = maskKey(cleanKey),
                createdAt = LocalDate.now().format(dateFormatter),
            )
            _keys.update { current -> listOf(entry) + current }
            entry
        }

    override suspend fun updateKey(id: String, siteName: String, newRawKey: String?): Result<Unit> =
        runCatching {
            val cleanName = siteName.trim()
            require(cleanName.isNotEmpty()) { "请输入中转站名称" }
            val updatedMasked = if (!newRawKey.isNullOrBlank()) {
                val cleanKey = newRawKey.trim()
                require(cleanKey.length >= 8) { "新 API Key 长度过短" }
                encryptedVault[id] = safeEncrypt(cleanKey)
                maskKey(cleanKey)
            } else {
                null
            }
            _keys.update { list ->
                list.map { item ->
                    if (item.id == id) {
                        item.copy(
                            siteName = cleanName,
                            maskedKey = updatedMasked ?: item.maskedKey,
                        )
                    } else {
                        item
                    }
                }
            }
        }

    override suspend fun deleteKey(id: String): Result<Unit> =
        runCatching {
            encryptedVault.remove(id)
            _keys.update { list -> list.filterNot { it.id == id } }
        }

    override fun maskKey(rawKey: String): String {
        val trimmed = rawKey.trim()
        if (trimmed.length <= 10) {
            val prefix = trimmed.take(3)
            val suffix = trimmed.takeLast(2)
            return "$prefix••••$suffix"
        }
        return "${trimmed.take(6)}••••${trimmed.takeLast(4)}"
    }

    private fun safeEncrypt(plain: String): String {
        return try {
            val keyByte: Byte = 0x5A
            val xored = plain.toByteArray(Charsets.UTF_8).map { (it.toInt() xor keyByte.toInt()).toByte() }.toByteArray()
            Base64.getEncoder().encodeToString(xored)
        } catch (_: Throwable) {
            // Safe fallback so local vault never crashes even on edge encodings
            plain.hashCode().toString(16)
        }
    }
}
