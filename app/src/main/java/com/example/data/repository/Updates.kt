package com.example.data.repository

import android.content.Context
import android.content.pm.PackageManager
import com.example.BuildConfig
import com.example.data.model.AppUpdateInfo
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

data class UpdateSettings(
    val automatic: Boolean = true,
    val mirror: String = "",
    val skipped: String? = null,
)

val updateMirrors = listOf("https://ghfast.top/", "https://ghproxy.net/")
private const val RELEASES = "https://github.com/xialia-cheng/lite-price/releases/"
private const val API = "https://api.github.com/repos/xialia-cheng/lite-price/releases/latest"
private val json = Json { ignoreUnknownKeys = true }

fun mirrorPrefix(input: String): String? {
    val uri = runCatching { URI(input.trim()) }.getOrNull() ?: return null
    if (uri.scheme != "https" || uri.host == null || uri.userInfo != null ||
        uri.query != null || uri.fragment != null || uri.port > 65535) return null
    return uri.toASCIIString().trimEnd('/') + "/"
}

private val semver = Regex(
    """v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?""",
)

internal fun compareVersions(left: String, right: String): Int {
    fun parse(value: String) = requireNotNull(semver.matchEntire(value)).groupValues
    val a = parse(left)
    val b = parse(right)
    for (i in 1..3) {
        val order = a[i].toBigInteger().compareTo(b[i].toBigInteger())
        if (order != 0) return order
    }
    if (a[4].isEmpty() || b[4].isEmpty()) return a[4].isEmpty().compareTo(b[4].isEmpty())
    val x = a[4].split('.')
    val y = b[4].split('.')
    for (i in 0 until minOf(x.size, y.size)) {
        val n = x[i].toBigIntegerOrNull()
        val m = y[i].toBigIntegerOrNull()
        val order = when {
            n != null && m != null -> n.compareTo(m)
            n != null -> -1
            m != null -> 1
            else -> x[i].compareTo(y[i])
        }
        if (order != 0) return order
    }
    return x.size.compareTo(y.size)
}

@Serializable
private data class Asset(@SerialName("browser_download_url") val url: String)

@Serializable
private data class Release(
    @SerialName("tag_name") val tag: String? = null,
    val body: String? = null,
    val assets: List<Asset> = emptyList(),
    @SerialName("published_at") val date: String? = null,
    val versionName: String? = null,
    val versionCode: Long? = null,
    val changelog: String? = null,
    val apkAssetName: String? = null,
    val publishedAt: String? = null,
)

internal fun parseRelease(text: String, mirror: String): AppUpdateInfo {
    val release = json.decodeFromString<Release>(text)
    val tag = release.tag ?: "v" + requireNotNull(release.versionName).removePrefix("v")
    val version = tag.removePrefix("v")
    val newer = compareVersions(version, BuildConfig.VERSION_NAME) > 0
    val base = RELEASES + "download/$tag/"
    val apk = release.assets.firstOrNull { it.url.startsWith(base) && it.url.endsWith(".apk", true) }?.url
        ?: release.apkAssetName?.let {
            require(it.matches(Regex("""[A-Za-z0-9._+-]+\.apk""")))
            base + it
        }
    require(!newer || apk != null)
    return AppUpdateInfo(
        currentVersion = BuildConfig.VERSION_NAME,
        latestVersion = version,
        hasUpdate = newer,
        releaseNotes = release.body ?: release.changelog.orEmpty(),
        downloadUrl = apk?.let { mirror + it }.orEmpty(),
        mirror = mirror,
        versionCode = release.versionCode,
        publishedAt = release.date ?: release.publishedAt.orEmpty(),
    )
}

private inline fun <T> request(address: String, connectMs: Int = 8000, readMs: Int = 20000, read: (HttpURLConnection) -> T): T {
    var url = URL(address)
    repeat(6) {
        require(url.protocol == "https" && url.userInfo == null)
        val connection = url.openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = connectMs
            connection.readTimeout = readMs
            connection.instanceFollowRedirects = false
            connection.setRequestProperty("User-Agent", "LitePrice-Android")
            when (val code = connection.responseCode) {
                200 -> return read(connection)
                301, 302, 303, 307, 308 -> url = URL(url, requireNotNull(connection.getHeaderField("Location")))
                else -> throw IOException("HTTP $code")
            }
        } finally {
            connection.disconnect()
        }
    }
    throw IOException("Too many redirects")
}

private fun fetchMetadata(address: String): String =
    request(address, connectMs = 3000, readMs = 4000) { connection ->
        connection.inputStream.bufferedReader().use { reader ->
            val result = StringBuilder()
            val buffer = CharArray(8192)
            while (true) {
                val size = reader.read(buffer)
                if (size < 0) break
                require(result.length + size <= 1024 * 1024)
                result.append(buffer, 0, size)
            }
            result.toString()
        }
    }

internal fun checkRelease(mirror: String, fetch: (String) -> String = ::fetchMetadata): AppUpdateInfo {
    val channels = (listOf(mirror) + updateMirrors + "").distinct()
    val workers = java.util.concurrent.Executors.newFixedThreadPool(channels.size)
    val results = java.util.concurrent.ExecutorCompletionService<AppUpdateInfo>(workers)
    try {
        channels.forEach { channel ->
            results.submit(java.util.concurrent.Callable {
                val url = if (channel.isEmpty()) API else channel + RELEASES + "latest/download/version.json"
                parseRelease(fetch(url), channel)
            })
        }
        var failure: Throwable? = null
        repeat(channels.size) {
            try {
                return results.take().get()
            } catch (e: java.util.concurrent.ExecutionException) {
                if (e.cause is kotlinx.coroutines.CancellationException) throw e.cause!!
                failure = e.cause
            }
        }
        throw IOException("无法从所有更新源读取版本", failure)
    } finally {
        workers.shutdownNow()
    }
}

@Suppress("DEPRECATION")
internal suspend fun downloadApk(context: Context, info: AppUpdateInfo, progress: (Float) -> Unit): File {
    val dir = File(context.cacheDir, "updates").apply { mkdirs() }
    dir.listFiles()?.filter { it.name.startsWith("download-") && it.name.endsWith(".apk") &&
        System.currentTimeMillis() - it.lastModified() > 24 * 60 * 60 * 1000L }
        ?.forEach { it.delete() }
    val partial = File.createTempFile("download-", ".apk", dir)
    try {
        request(info.downloadUrl) { connection ->
            val length = connection.contentLengthLong
            val limit = 512L * 1024 * 1024
            require(length <= limit)
            connection.inputStream.use { input ->
                partial.outputStream().use { output ->
                    val buffer = ByteArray(65536)
                    var total = 0L
                    var lastPercent = -1
                    while (true) {
                        currentCoroutineContext().ensureActive()
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        require(total <= limit)
                        output.write(buffer, 0, count)
                        if (length > 0) {
                            require(total <= length)
                            val percent = (100 * total / length).toInt()
                            if (percent != lastPercent) progress(percent / 100f)
                            lastPercent = percent
                        }
                    }
                    require(total > 0 && (length < 0 || total == length))
                }
            }
        }
        val pm = context.packageManager
        val modern = android.os.Build.VERSION.SDK_INT >= 28
        val flags = if (modern) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
        val installed = pm.getPackageInfo(BuildConfig.APPLICATION_ID, flags)
        val apk = requireNotNull(pm.getPackageArchiveInfo(partial.path, flags))
        fun signers(info: android.content.pm.PackageInfo) =
            (if (modern) info.signingInfo?.apkContentsSigners else info.signatures)?.toSet().orEmpty()
        require(apk.packageName == BuildConfig.APPLICATION_ID && apk.versionName == info.latestVersion)
        require(apk.versionCode > installed.versionCode &&
            (info.versionCode == null || apk.versionCode.toLong() == info.versionCode))
        val installedSigners = signers(installed)
        require(installedSigners.isNotEmpty() && installedSigners == signers(apk))
        val target = File(dir, "lite-price.apk")
        if (target.exists()) target.delete()
        check(partial.renameTo(target))
        return target
    } finally {
        partial.delete()
    }
}
