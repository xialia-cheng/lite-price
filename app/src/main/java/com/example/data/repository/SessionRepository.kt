package com.example.data.repository

import com.example.BuildConfig
import com.example.data.model.UserAccount
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

@Serializable
private class UserDto(val email: String, val role: String)

@Serializable
private class SessionDto(val user: UserDto, val token: String)

@Serializable
private class TokenDto(val token: String)

@Serializable
internal class OkDto(val ok: Boolean) {
    fun requireSuccess() = check(ok) { "操作未完成" }
}

@Serializable
private class SessionTimes(val iat: Long, val exp: Long)

// One encrypted record binds the token and its display metadata to an exact service root.
// Expiry is a client-side upper bound only. Authorization is always checked by the server.
@Serializable
private class StoredSession(val origin: String, val token: String, val user: UserDto) {
    fun account(now: Long): UserAccount {
        val claims = runCatching {
            require(token.length in 1..16384 && token.none { it.isWhitespace() })
            val parts = token.split('.')
            require(parts.size == 3 && parts.none { it.isEmpty() })
            apiJson.decodeFromString<SessionTimes>(Base64.getUrlDecoder().decode(parts[1]).decodeToString())
        }.getOrNull() ?: throw ServiceError(401, "服务返回的会话无效")
        val expiry = minOf(claims.exp, claims.iat + 30 * 86400L)
        if (claims.iat !in 0..(now + 300) || expiry <= now || expiry <= claims.iat) {
            throw ServiceError(401, "登录已过期，请重新登录")
        }
        val issued = Instant.ofEpochSecond(claims.iat).atZone(ZoneId.systemDefault())
        return UserAccount(
            email = user.email,
            role = user.role,
            sessionDaysRemaining = ((expiry - now + 86399) / 86400).coerceAtMost(30).toInt(),
            tokenIssuedAt = issued.format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")),
        )
    }
}

/**
 * Persist only a non-secret restore permission outside the vault. Revoke it before deleting a
 * token, so a transient encrypted-file deletion failure cannot resurrect a signed-out session.
 * If writing the permission fails, deleting the vault is independently sufficient to revoke.
 */
internal class RevocableSessionStore(
    private val readVault: () -> String?,
    private val writeVault: (String?) -> Unit,
    private val mayRestore: () -> Boolean,
    private val allowRestore: (Boolean) -> Boolean,
) {
    fun read(): String? = if (mayRestore()) readVault() else null

    fun write(value: String?) {
        if (value == null) {
            val blocked = runCatching { allowRestore(false) }.getOrDefault(false)
            val deleted = runCatching { writeVault(null) }.isSuccess
            check(blocked || deleted) { "本机会话清除失败，请检查设备存储" }
        } else {
            writeVault(value)
            if (!runCatching { allowRestore(true) }.getOrDefault(false)) {
                runCatching { writeVault(null) }
                throw IllegalStateException("无法持久保存会话，请检查设备存储")
            }
        }
    }
}

internal class ServerScope(
    val origin: String,
    val market: RemoteMarket? = null,
    val restoring: Boolean = false,
) {
    val demo: Boolean get() = origin.isEmpty()
}

internal class SessionRepository(
    initialOrigin: String,
    private val readEncrypted: () -> String?,
    private val writeEncrypted: (String?) -> Unit,
    private val transport: ApiTransport = UrlConnectionTransport,
    private val now: () -> Long = { Instant.now().epochSecond },
) : AuthRepository {
    private var local = FakeAuthRepository()
    private val state = MutableStateFlow(ServerScope(initialOrigin, restoring = initialOrigin.isNotEmpty()))
    val scope = state.asStateFlow()
    override val isDemo: Boolean get() = state.value.demo
    private val account = MutableStateFlow(if (isDemo) local.currentUser.value else null)
    override val currentUser = account.asStateFlow()

    suspend fun restore() = withContext(Dispatchers.IO) {
        synchronized(this@SessionRepository) {
            val route = state.value
            if (route.restoring) {
                // A temporarily locked keystore must not erase valid data.
                val raw = runCatching { readEncrypted() }.getOrNull()
                val saved = runCatching {
                    val record = apiJson.decodeFromString<StoredSession>(requireNotNull(raw))
                    require(record.origin == route.origin)
                    record to record.account(now())
                }.getOrNull()
                if (saved == null) {
                    if (raw != null) runCatching { writeEncrypted(null) }
                    state.value = ServerScope(route.origin)
                } else {
                    install(saved.first, saved.second)
                }
            }
        }
    }

    @Synchronized
    fun switchServer(origin: String) {
        val route = state.value
        if (origin == route.origin) return
        if (!route.demo) writeEncrypted(null)
        route.market?.api?.close()
        if (origin.isEmpty()) local = FakeAuthRepository()
        account.value = if (origin.isEmpty()) local.currentUser.value else null
        state.value = ServerScope(origin)
    }

    @Synchronized
    private fun clearIfCurrent(api: LiteApi) {
        val route = state.value
        if (route.market?.api !== api) return
        api.close()
        account.value = null
        state.value = ServerScope(route.origin)
        writeEncrypted(null)
    }

    private fun install(record: StoredSession, user: UserAccount) {
        state.value.market?.api?.close()
        val client = LiteApi(record.origin, transport, record.token, ::clearIfCurrent)
        state.value = ServerScope(record.origin, RemoteMarket(client, now))
        account.value = user
    }

    @Synchronized
    private fun accept(route: ServerScope, token: String, user: UserDto): UserAccount {
        check(state.value === route) { "服务器已切换，请重新登录" }
        val record = StoredSession(route.origin, token, user)
        val next = record.account(now())
        writeEncrypted(apiJson.encodeToString(StoredSession.serializer(), record))
        install(record, next)
        return next
    }

    private suspend fun <T> routed(
        demo: suspend FakeAuthRepository.() -> Result<T>,
        remote: (ServerScope) -> T,
    ): Result<T> {
        val route = state.value
        if (!route.demo) return ioResult { remote(route) }
        val fake = local
        val result = fake.demo()
        synchronized(this) {
            if (route === state.value) account.value = fake.currentUser.value
        }
        return result
    }

    private fun authenticate(
        route: ServerScope,
        email: String,
        password: String,
        invitation: String? = null,
        verificationCode: String? = null,
    ): UserAccount {
        val path = if (invitation == null) "/v1/auth/login" else "/v1/auth/register"
        val payload = buildJsonObject {
            put("email", email.trim())
            put("password", password)
            if (invitation != null) {
                put("invite_code", invitation.trim())
                put("verification_code", requireNotNull(verificationCode).trim())
            }
        }
        val response = LiteApi(route.origin, transport).send<SessionDto>(path, payload)
        return accept(route, response.token, response.user)
    }

    override suspend fun login(email: String, password: String) =
        routed({ login(email, password) }) { authenticate(it, email, password) }

    override suspend fun requestRegisterCode(email: String, inviteCode: String) =
        routed({ requestRegisterCode(email, inviteCode) }) {
            LiteApi(it.origin, transport).send<OkDto>(
                "/v1/auth/register-code",
                buildJsonObject {
                    put("email", email.trim())
                    put("invite_code", inviteCode.trim())
                },
            ).requireSuccess()
            "验证码已发送至注册邮箱，10 分钟内有效"
        }

    override suspend fun registerWithInviteCode(
        email: String,
        password: String,
        inviteCode: String,
        verificationCode: String,
    ) = routed({ registerWithInviteCode(email, password, inviteCode, verificationCode) }) {
        authenticate(it, email, password, inviteCode, verificationCode)
    }

    override suspend fun sendResetCode(email: String) = routed({ sendResetCode(email) }) {
        LiteApi(it.origin, transport).send<OkDto>(
            "/v1/auth/reset-request",
            buildJsonObject { put("email", email.trim()) },
        ).requireSuccess()
        FakeAuthRepository.ANTI_ENUMERATION_RESET_NOTICE
    }

    override suspend fun confirmResetPassword(email: String, code: String, newPassword: String) =
        routed({ confirmResetPassword(email, code, newPassword) }) { route ->
            LiteApi(route.origin, transport).send<OkDto>(
                "/v1/auth/reset-confirm",
                buildJsonObject {
                    put("email", email.trim())
                    put("code", code.trim())
                    put("new_password", newPassword)
                },
            ).requireSuccess()
            route.market?.api?.let(::clearIfCurrent)
            Unit
        }

    override suspend fun changePassword(oldPassword: String, newPassword: String) =
        routed({ changePassword(oldPassword, newPassword) }) { route ->
            val api = checkNotNull(route.market?.api) { "请先登录" }
            val user = checkNotNull(account.value) { "请先登录" }
            val renewed = api.send<TokenDto>(
                "/v1/me/change-password",
                buildJsonObject {
                    put("old_password", oldPassword)
                    put("new_password", newPassword)
                },
            )
            try {
                accept(route, renewed.token, UserDto(user.email, user.role))
            } catch (e: Exception) {
                clearIfCurrent(api) // The old token has already been revoked.
                throw e
            }
            Unit
        }

    override suspend fun deleteAccount(password: String) = routed({ deleteAccount(password) }) {
        val api = checkNotNull(it.market?.api) { "请先登录" }
        api.send<OkDto>(
            "/v1/me",
            buildJsonObject { put("password", password) },
            method = "DELETE",
        ).requireSuccess()
        clearIfCurrent(api)
    }

    override suspend fun logout() = routed({ logout() }) {
        it.market?.api?.let(::clearIfCurrent)
        Unit
    }

    @Synchronized
    override fun debugSkipLogin() {
        if (!BuildConfig.DEBUG || !isDemo) return
        local.debugSkipLogin()
        account.value = local.currentUser.value
    }
}
