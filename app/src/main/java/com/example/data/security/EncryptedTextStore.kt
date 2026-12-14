package com.example.data.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * A single authenticated envelope per purpose, outside Android cloud backup / device transfer.
 * Synchronous: call on the IO dispatcher. The injectable provider is for JVM tests only.
 * A failed read is NOT treated as an empty vault, and never triggers a weaker key fallback.
 */
class EncryptedTextStore internal constructor(
    private val file: File,
    private val keyProvider: (create: Boolean) -> SecretKey,
) {
    constructor(context: Context, name: String) : this(
        File(context.noBackupFilesDir, "liteprice-" + checkedName(name) + ".vault"),
        { create -> androidKey(context.packageName + ".vault." + name, create) },
    )

    fun read(): String? = protectedIo {
        if (Files.notExists(file.toPath())) return@protectedIo null
        val bytes = file.readBytes()
        require(bytes.size >= 1 + IV_BYTES + TAG_BITS / 8 && bytes[0] == VERSION)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(
            Cipher.DECRYPT_MODE,
            keyProvider(false),
            GCMParameterSpec(TAG_BITS, bytes, 1, IV_BYTES),
        )
        cipher.updateAAD(file.name.toByteArray())
        val plain = cipher.doFinal(bytes, 1 + IV_BYTES, bytes.size - 1 - IV_BYTES)
        try {
            String(plain, Charsets.UTF_8)
        } finally {
            plain.fill(0)
        }
    }

    fun write(value: String?) = protectedIo {
        if (value == null) {
            Files.deleteIfExists(file.toPath())
            return@protectedIo
        }
        val cipher = Cipher.getInstance(TRANSFORMATION)
        // AndroidKeyStore generates a fresh, unpredictable IV for every encryption.
        cipher.init(Cipher.ENCRYPT_MODE, keyProvider(true))
        val iv = cipher.iv
        require(iv.size == IV_BYTES)
        cipher.updateAAD(file.name.toByteArray())
        val plain = value.toByteArray()
        val ciphertext = try {
            cipher.doFinal(plain)
        } finally {
            plain.fill(0)
        }
        val pending = File.createTempFile(file.name, ".pending", file.parentFile)
        try {
            FileOutputStream(pending).use { out ->
                out.write(VERSION.toInt())
                out.write(iv)
                out.write(ciphertext)
                out.fd.sync()
            }
            Files.move(
                pending.toPath(), file.toPath(),
                StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING,
            )
        } finally {
            pending.delete()
        }
        Unit
    }

    private inline fun <T> protectedIo(block: () -> T): T = synchronized(lock) {
        try {
            block()
        } catch (_: Exception) {
            // Do not pass path, provider details, or payloads to a log/UI exception handler.
            throw IllegalStateException("本机加密存储暂不可用，请解锁设备后重试")
        }
    }

    private companion object {
        val lock = Any()
        const val VERSION: Byte = 1
        const val IV_BYTES = 12
        const val TAG_BITS = 128
        const val KEYSTORE = "AndroidKeyStore"
        const val TRANSFORMATION = "AES/GCM/NoPadding"

        fun checkedName(name: String): String {
            require(name.matches(Regex("[A-Za-z0-9_.-]{1,64}")))
            return name
        }

        fun androidKey(alias: String, create: Boolean): SecretKey {
            val store = KeyStore.getInstance(KEYSTORE).apply { load(null) }
            (store.getKey(alias, null) as? SecretKey)?.let { return it }
            check(create && !store.containsAlias(alias))
            val spec = KeyGenParameterSpec.Builder(
                alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            ).setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
            return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
                .apply { init(spec) }
                .generateKey()
        }
    }
}
