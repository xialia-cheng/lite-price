package com.example

import com.example.data.repository.checkRelease
import com.example.data.repository.compareVersions
import com.example.data.repository.mirrorPrefix
import com.example.data.repository.parseRelease
import com.example.data.repository.updateMirrors
import java.io.IOException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdatesTest {
    private val releases = "https://github.com/xialia-cheng/lite-price/releases/"
    private val version = "999999999999.2.0"
    private val apk = "lite-price-v$version.apk"
    private val url = "${releases}download/v$version/$apk"
    private val manifest = """{"versionName":"$version","versionCode":42,"changelog":"修复",
        "apkAssetName":"$apk","publishedAt":"2026-12-01T00:00:00Z"}"""

    @Test fun semverPrecedence() {
        assertTrue(compareVersions("v1.10.0", "1.9.9") > 0)
        assertTrue(compareVersions("1.1.0-rc.2", "1.1.0-rc.10") < 0)
        assertTrue(compareVersions("1.1.0-rc.1", "1.1.0") < 0)
        assertEquals(0, compareVersions("1.0.0+42", "v1.0.0"))
    }

    @Test fun directUsesApiAndSelectsApk() {
        val info = checkRelease("") { endpoint ->
            if (endpoint != "https://api.github.com/repos/xialia-cheng/lite-price/releases/latest") throw IOException()
            """{"tag_name":"v$version","body":"notes","assets":[
                {"browser_download_url":"${url}.sha256"},{"browser_download_url":"$url"}]}"""
        }
        assertTrue(info.hasUpdate)
        assertEquals(url, info.downloadUrl)
        assertEquals("notes", info.releaseNotes)
    }

    @Test fun directFailureSwitchesBothRequestsToWorkingMirror() {
        val expected = updateMirrors.last() + releases + "latest/download/version.json"
        val info = checkRelease("") {
            if (it != expected) throw IOException()
            manifest
        }
        assertEquals(updateMirrors.last() + url, info.downloadUrl)
        assertEquals(42L, info.versionCode)
        assertEquals("修复", info.releaseNotes)
    }

    @Test fun customMirrorNeverProxiesApi() {
        val mirror = requireNotNull(mirrorPrefix(" https://example.org/proxy "))
        assertEquals("https://example.org/proxy/", mirror)
        val info = checkRelease(mirror) {
            if (it != mirror + releases + "latest/download/version.json") throw IOException()
            manifest
        }
        assertEquals(mirror + url, info.downloadUrl)
        assertNull(mirrorPrefix("http://example.org"))
        assertNull(mirrorPrefix("https://user:pass@example.org"))
    }

    @Test fun fastValidMirrorWinsWithoutWaitingForSlowSelectedChannel() {
        val selected = "https://slow.example/"
        val slowStarted = java.util.concurrent.CountDownLatch(1)
        val finish = java.util.concurrent.CountDownLatch(1)
        try {
            val result = checkRelease(selected) { endpoint ->
                when {
                    endpoint.startsWith(selected) -> {
                        slowStarted.countDown()
                        finish.await(5, java.util.concurrent.TimeUnit.SECONDS)
                        manifest
                    }
                    endpoint.startsWith(updateMirrors.first()) -> {
                        check(slowStarted.await(5, java.util.concurrent.TimeUnit.SECONDS))
                        manifest
                    }
                    else -> "not json"
                }
            }
            assertEquals(updateMirrors.first() + url, result.downloadUrl)
        } finally {
            finish.countDown()
        }
    }

    @Test fun currentReleaseIsNotOfferedAndInvalidAssetIsRejected() {
        assertFalse(parseRelease("""{"tag_name":"v${BuildConfig.VERSION_NAME}"}""", "").hasUpdate)
        assertTrue(runCatching { parseRelease(manifest.replace(apk, "../other.apk"), "") }.isFailure)
    }
}
