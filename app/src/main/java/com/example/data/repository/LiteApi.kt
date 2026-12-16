package com.example.data.repository

import com.example.data.model.LatencyCheckResult
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.Locale
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

internal val apiJson = Json { ignoreUnknownKeys = true }

internal const val LEGACY_SERVER_PLACEHOLDER = "https://price-api.local.example.com"

internal fun serverAddress(input: String): String {
    val text = input.trim().trimEnd('/')
    if (text.isEmpty() && input.isBlank()) return ""
    val uri = runCatching { URI(text) }.getOrNull()
    require(uri != null && uri.scheme.equals("https", ignoreCase = true) &&
        !uri.host.isNullOrBlank() && uri.rawUserInfo == null &&
        uri.rawQuery == null && uri.rawFragment == null &&
        (uri.port == -1 || uri.port in 1..65535) && uri.normalize() == uri
    ) { "请填写不含账号、查询参数或片段的 HTTPS 服务地址" }
    return "https://" + uri.rawAuthority.lowercase(Locale.ROOT) + uri.rawPath
}

// Do not generate toString for requests: headers and JSON may contain credentials.
internal class ApiRequest(
    val url: String,
    val method: String,
    val headers: Map<String, String>,
    val body: String?,
)

internal class ApiResponse(
    val status: Int,
    val body: String = "",
    val headers: Map<String, String> = emptyMap(),
) {
    fun header(key: String) = headers.entries.firstOrNull { it.key.equals(key, true) }?.value
}

internal fun interface ApiTransport {
    fun execute(request: ApiRequest): ApiResponse
}

internal object UrlConnectionTransport : ApiTransport {
    override fun execute(request: ApiRequest): ApiResponse {
        val connection = URL(request.url).openConnection() as HttpURLConnection
        try {
            connection.apply {
                instanceFollowRedirects = false // Never forward Bearer credentials to another origin.
                useCaches = false
                connectTimeout = 8_000
                readTimeout = 12_000
                requestMethod = request.method
                request.headers.forEach { (key, value) -> setRequestProperty(key, value) }
                request.body?.let {
                    val bytes = it.toByteArray(Charsets.UTF_8)
                    doOutput = true
                    setFixedLengthStreamingMode(bytes.size)
                    outputStream.use { stream -> stream.write(bytes) }
                }
            }
            val status = connection.responseCode
            val headers = connection.headerFields.entries.mapNotNull { (key, values) ->
                if (key == null) null else values?.firstOrNull()?.let { key to it }
            }.toMap()
            // Conditional responses and redirects need no response body.
            if (status == 304 || status in 300..399) {
                return ApiResponse(status, headers = headers)
            }
            val input = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = input?.use { stream ->
                val buffer = ByteArray(8192)
                val out = ByteArrayOutputStream()
                while (true) {
                    val n = stream.read(buffer)
                    if (n < 0) break
                    if (out.size() + n > 2 * 1024 * 1024) throw IOException("Response too large")
                    out.write(buffer, 0, n)
                }
                out.toString("UTF-8")
            }.orEmpty()
            return ApiResponse(status, body, headers)
        } finally {
            connection.disconnect()
        }
    }
}

internal class ServiceError(val status: Int, message: String) : IOException(message)

@Serializable
private class ErrorDto(val code: String)

@Serializable
private class HealthDto(val version: String, val db: Boolean)

private fun apiFailure(response: ApiResponse, code: String?): ServiceError {
    // Never display an arbitrary server body or an exception containing request data.
    val message = when (code) {
        "invalid_invite" -> "邀请码无效或已过期"
        "email_taken" -> "邮箱已注册"
        "invalid_credentials" -> "邮箱或密码错误"
        "invalid_reset_code", "invalid_register_code" -> "验证码无效，请核对后重试"
        "reset_code_expired", "register_code_expired" -> "验证码已过期，请重新获取"
        else -> when (response.status) {
            400 -> "请求参数错误，请核对输入"
            401 -> "登录已失效，请重新登录"
            403 -> "当前账号没有权限"
            404 -> "未找到对应记录"
            429 -> "请求过于频繁，请稍后重试"
            else -> "服务暂不可用（HTTP ${response.status}）"
        }
    }
    return ServiceError(response.status, message)
}

internal suspend fun <T> ioResult(block: suspend () -> T): Result<T> = withContext(Dispatchers.IO) {
    try {
        Result.success(block())
    } catch (c: CancellationException) {
        throw c
    } catch (e: Exception) {
        Result.failure(e)
    }
}

/**
 * One instance per endpoint and session, never a process-wide response cache. The path includes
 * the entire query (page cursor, window etc.). A tag is saved only after decoding succeeded.
 */
internal class LiteApi(
    val origin: String,
    private val transport: ApiTransport,
    private val token: String? = null,
    private val onUnauthorized: (LiteApi) -> Unit = {},
) {
    private class Cached(val tag: String, val json: String)
    private val cache = LinkedHashMap<String, Cached>(16, 0.75f, true)
    @Volatile private var closed = false

    fun close() = synchronized(cache) {
        closed = true
        cache.clear()
    }

    fun <T> request(
        path: String,
        method: String = "GET",
        body: JsonObject? = null,
        decode: (String) -> T,
    ): T {
        check(!closed) { "会话已切换" }
        require(path.startsWith("/v1/") || path == "/health")
        val cached = if (method == "GET") synchronized(cache) { cache[path] } else null
        val headers = buildMap {
            put("Accept", "application/json")
            if (body != null) put("Content-Type", "application/json; charset=utf-8")
            if (token != null) put("Authorization", "Bearer $token")
            if (cached != null) put("If-None-Match", cached.tag)
        }
        val response = try {
            transport.execute(ApiRequest(origin + path, method, headers, body?.toString()))
        } catch (e: IOException) {
            throw ServiceError(0, "连接失败，请检查网络和服务地址")
        }
        check(!closed) { "会话已切换" }
        if (response.status != 304 && response.status !in 200..299) {
            val code = try { apiJson.decodeFromString<ErrorDto>(response.body).code }
            catch (_: IllegalArgumentException) { null }
            if (response.status == 401 && token != null && code != "invalid_credentials") onUnauthorized(this)
            throw apiFailure(response, code)
        }
        val text = if (response.status == 304) {
            cached?.json ?: throw ServiceError(304, "没有可复用的缓存，请重试")
        } else response.body
        val value = try {
            decode(text)
        } catch (e: IllegalArgumentException) {
            throw ServiceError(response.status, "服务返回的数据格式有误")
        }
        synchronized(cache) {
            check(!closed) { "会话已切换" }
            if (method == "GET" && response.status != 304 && cache[path] === cached) {
                val tag = response.header("ETag")
                cache.remove(path)
                if (!tag.isNullOrBlank() && tag.length <= 512 &&
                    !response.header("Cache-Control").orEmpty().contains("no-store", true)
                ) {
                    cache[path] = Cached(tag, text)
                    while (cache.size > 64 || cache.values.sumOf { it.json.length } > 2_000_000) {
                        cache.remove(cache.keys.first())
                    }
                }
            }
        }
        return value
    }

    inline fun <reified T> get(path: String): T =
        request(path) { apiJson.decodeFromString<T>(it) }

    inline fun <reified T> send(path: String, body: JsonObject? = null, method: String = "POST"): T =
        request(path, method, body) { apiJson.decodeFromString<T>(it) }
}

internal fun probeHealth(address: String, transport: ApiTransport): LatencyCheckResult {
    val origin = serverAddress(address)
    require(origin.isNotEmpty()) { "请先填写服务地址" }
    val start = System.nanoTime()
    // A test address is independent of the active server. Never attach the current JWT.
    val health = LiteApi(origin, transport).get<HealthDto>("/health")
    val elapsed = (System.nanoTime() - start) / 1_000_000
    return LatencyCheckResult(health.db, elapsed.coerceIn(0, Int.MAX_VALUE.toLong()).toInt(), health.version)
}
