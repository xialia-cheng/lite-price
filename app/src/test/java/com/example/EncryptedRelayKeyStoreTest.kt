package com.example

import com.example.data.security.AndroidLocalRelayKeyStore
import com.example.data.security.EncryptedTextStore
import java.io.File
import javax.crypto.KeyGenerator
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class EncryptedRelayKeyStoreTest {
    @get:Rule val temporary = TemporaryFolder()

    // JVM-only provider. It never persists a key or substitutes for AndroidKeyStore in the APK.
    private fun ephemeralKey() = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
    private val key = ephemeralKey()
    private val file get() = File(temporary.root, "relay.vault")
    private fun encrypted() = EncryptedTextStore(file) { key }
    private fun open() = AndroidLocalRelayKeyStore(encrypted(), Dispatchers.Unconfined)

    @Test fun arbitraryTextRoundTripsWithFreshIvAndAuthenticatedPurpose() {
        val storage = encrypted()
        assertNull(storage.read())
        val text = "synthetic-session-，仅供测试"
        storage.write(text)
        val original = file.readBytes()
        assertFalse(String(original).contains(text))
        assertEquals(text, encrypted().read())
        storage.write(text)
        assertFalse(original.contentEquals(file.readBytes()))
        val otherFile = File(temporary.root, "session.vault")
        file.copyTo(otherFile)
        assertTrue(runCatching { EncryptedTextStore(otherFile) { key }.read() }.isFailure)
        assertTrue(runCatching { EncryptedTextStore(file) { ephemeralKey() }.read() }.isFailure)
        val changed = file.readBytes()
        changed[changed.lastIndex] = (changed.last().toInt() xor 1).toByte()
        file.writeBytes(changed)
        assertTrue(runCatching { storage.read() }.isFailure)
        storage.write(null)
        assertFalse(file.exists())
        assertNull(storage.read())
    }

    @Test fun persistenceAndEditsExposeOnlyMaskedValues() = runBlocking {
        val secret = "test-only-example-12345"
        val store = open()
        assertTrue(store.observeKeys().first().isEmpty())
        assertTrue(store.addKey(" ", secret).isFailure)
        assertTrue(store.addKey("名称", "123").isFailure)
        assertTrue(store.addKey(secret, secret).isFailure)
        assertFalse(file.exists())
        val saved = store.addKey("  示例中转  ", secret).getOrThrow()
        assertEquals("示例中转", saved.siteName)
        assertFalse(saved.toString().contains(secret))
        assertEquals("test-o••••2345", saved.maskedKey)
        assertFalse(String(file.readBytes()).contains(secret))
        assertFalse(String(file.readBytes()).contains(saved.siteName))
        assertEquals(listOf(saved), open().observeKeys().first())
        val reopened = open()
        reopened.updateKey(saved.id, "新名称", null).getOrThrow()
        assertTrue(encrypted().read()!!.contains(secret))
        assertEquals(saved.copy(siteName = "新名称"), open().observeKeys().first().single())
        reopened.updateKey(saved.id, "新名称", "12345678").getOrThrow()
        assertFalse(encrypted().read()!!.contains(secret))
        assertEquals("123••••78", open().observeKeys().first().single().maskedKey)
        assertTrue(reopened.updateKey("absent", "新名称", null).isFailure)
        reopened.deleteKey(saved.id).getOrThrow()
        assertTrue(open().observeKeys().first().isEmpty())
        assertFalse(file.exists())
    }

    @Test fun unavailableKeyOrDamagedStorageNeverFallsBackToPlaintextOrOverwritesRecords() = runBlocking {
        val secret = "synthetic-test-secret"
        val failing = EncryptedTextStore(file) { throw IllegalStateException(secret) }
        val store = AndroidLocalRelayKeyStore(failing, Dispatchers.Unconfined)
        assertTrue(store.observeKeys().first().isEmpty())
        val result = store.addKey("站点", secret)
        assertTrue(result.isFailure)
        assertFalse(result.exceptionOrNull().toString().contains(secret))
        assertTrue(store.observeKeys().first().isEmpty())
        assertFalse(file.exists())

        open().addKey("站点", secret).getOrThrow()
        val intact = file.readBytes()
        assertTrue(store.addKey("另一个站点", secret).isFailure)
        assertArrayEquals(intact, file.readBytes())
        file.writeBytes(intact.copyOf(9))
        assertTrue(open().addKey("新站点", secret).isFailure)
        assertArrayEquals(intact.copyOf(9), file.readBytes())
    }

    @Test fun concurrentSavesDoNotDropEntries() = runBlocking {
        val store = open()
        (1..8).map { n ->
            async(Dispatchers.Default) {
                store.addKey("站点" + n, "synthetic-test-" + n).getOrThrow()
            }
        }.awaitAll()
        assertEquals(8, open().observeKeys().first().map { it.id }.toSet().size)
    }
}
