package com.example.data.repository

import com.example.data.model.EligibilityStatus
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.OfferDetail
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSortMode
import com.example.data.model.OfferSummary
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PriceHistorySeries
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.RelaySite
import com.example.data.model.RiskLevel
import com.example.data.model.SourceLatencyItem
import com.example.data.model.StudentPerk
import java.net.URLEncoder
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.sync.withPermit
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

private fun encode(value: String) = URLEncoder.encode(value, "UTF-8").replace("+", "%20")

private fun String.spuId(): Long =
    requireNotNull(toLongOrNull()?.takeIf { it > 0 }) { "商品编号无效" }

private suspend inline fun <reified T> LiteApi.pages(path: String): List<T> {
    val result = mutableListOf<T>()
    val seen = mutableSetOf<String>()
    var cursor: String? = null
    do {
        currentCoroutineContext().ensureActive()
        val suffix = cursor?.let { (if ('?' in path) "&" else "?") + "cursor=" + encode(it) }.orEmpty()
        val page = get<PageDto<T>>(path + suffix)
        result.addAll(page.items)
        cursor = page.cursor
        check(cursor == null || (seen.add(cursor) && seen.size <= 50)) { "服务返回的分页信息有误" }
    } while (cursor != null)
    return result
}

@Serializable
private class SearchDto(val type: String, val key: String, val name: String)

@Serializable
private class RankingDto(@SerialName("official_input_cents") val input: Long? = null)

/** Coalesce simultaneous collectors (home, compare, profile) and rapid local filter changes. */
private class Recent<T : Any> {
    private val mutex = Mutex()
    @Volatile private var value: T? = null
    private var at = 0L

    fun snapshot(): T? = value

    suspend fun get(force: Boolean = false, load: suspend () -> T): T = mutex.withLock {
        val current = value
        if (!force && current != null && System.nanoTime() - at < 120_000_000_000L) return@withLock current
        currentCoroutineContext().ensureActive()
        load().also {
            value = it
            at = System.nanoTime()
        }
    }

    suspend fun invalidate() = mutex.withLock { value = null }
    suspend fun replace(new: T) = mutex.withLock { value = new; at = System.nanoTime() }
}

/** All caches and mutation signals die with one authenticated server session. */
internal class RemoteMarket(val api: LiteApi, private val now: () -> Long) {
    private val deals = Recent<List<DealDto>>()
    private val highRisk = Recent<List<DealDto>>()
    private val favorites = Recent<List<FavoriteDto>>()
    private val changes = Recent<List<ChangeDto>>()
    private val sources = Recent<List<SourceDto>>()
    private val studentPerks = Recent<List<PerkDto>>()
    private val details = LinkedHashMap<Long, Recent<DetailDto>>(32, 0.75f, true)
    private val slots = Semaphore(6)
    private val toggleLock = Mutex()
    val revision = MutableStateFlow(0L)
    val sourceRevision = MutableStateFlow(0L)
    @Volatile var perkCount = 0
        private set

    private class PendingFavorite(val added: Boolean, val known: Boolean)
    // Keep older requests while queued taps can still be cancelled.
    private val pendingFavorites = mutableMapOf<String, MutableList<PendingFavorite>>()

    // Mutations only use confirmed server IDs, never the optimistic placeholder.
    private suspend fun favoriteRows() =
        favorites.get { api.pages<FavoriteDto>("/v1/favorites").filter { it.type == "spu" } }

    private suspend fun visibleFavorites(): List<FavoriteDto> {
        synchronized(pendingFavorites) {
            if (pendingFavorites.isNotEmpty()) {
                val rows = favorites.snapshot().orEmpty().filterNot { it.target in pendingFavorites }
                return rows + pendingFavorites.mapNotNull { (id, queue) ->
                    if (queue.last().added) FavoriteDto(-1L, "spu", id) else null
                }
            }
        }
        return favoriteRows()
    }

    private suspend fun detailRow(id: Long): DetailDto {
        val holder = synchronized(details) {
            details.getOrPut(id) { Recent() }.also {
                if (details.size > 500) details.remove(details.keys.first())
            }
        }
        return holder.get {
            slots.withPermit {
                api.get<DetailDto>("/v1/spu/$id").also {
                    check(it.deal.id == id && it.history.spuId == id) { "商品详情与请求不匹配" }
                }
            }
        }
    }

    private suspend fun <T : Any> resolve(ids: List<Long>, map: (DetailDto) -> T?): List<T> = coroutineScope {
        // Resolve legacy servers, quote-level filters and watchlists with bounded concurrency.
        val first429 = AtomicReference<ServiceError?>(null)
        val results = ids.distinct().map { id ->
            async {
                try {
                    map(detailRow(id))
                } catch (e: ServiceError) {
                    if (e.status == 404) return@async null
                    if (e.status != 429) throw e

                    // Retry once outside the request slot so other details can make progress.
                    delay(400L + (id % 5) * 100L)
                    try {
                        map(detailRow(id))
                    } catch (retryErr: ServiceError) {
                        when (retryErr.status) {
                            404 -> null
                            429 -> {
                                first429.compareAndSet(null, retryErr)
                                null
                            }
                            else -> throw retryErr
                        }
                    }
                }
            }
        }.awaitAll().filterNotNull()
        // A throttled page is not an empty catalog. Keep the original error for the retry UI.
        if (results.isEmpty()) first429.get()?.let { throw it }
        results
    }

    suspend fun offers(text: String, filter: OfferFilterState): List<OfferSummary> {
        val query = text.trim()
        val observation = filter.category == "风险观察"
        val selected = visibleFavorites().map { it.target }.toSet()
        val standard = deals.get { api.pages<DealDto>("/v1/deals") }
        val risk = if (observation) highRisk.get {
            api.pages<DealDto>("/v1/deals?section=high_risk")
        } else emptyList()
        val matches = (standard + risk).filter { row ->
            row.id > 0 && (observation || row.risk == "normal") &&
                (query.isEmpty() || row.name.contains(query, true) || row.categoryName.contains(query, true)) &&
                when (filter.category) {
                    "风险观察", "全部" -> true
                    "★ 收藏" -> row.id.toString() in selected
                    "影音办公" -> row.category in setOf("media", "office")
                    else -> filter.category == row.categoryName
                }
        }
        fun include(item: OfferSummary): Boolean = if (observation) item.riskLevel == RiskLevel.HIGH
            else item.hasCurrentPrice && item.riskLevel != RiskLevel.HIGH &&
                (!filter.hideNonStandard || !item.referenceOnly)

        // A filter may select a different seller, so never test it against just the best offer.
        val direct = !observation && (filter.deliveryType == null || filter.deliveryType == "全部") &&
            !filter.onlyVerified24h && filter.minWarrantyDays == 0 && filter.maxBudget == null &&
            standard.all { it.hasLinkOffer != null }
        val summaries = if (direct) {
            val timestamp = now()
            matches.distinctBy { it.id }.mapNotNull { row ->
                row.toOfferSummary(timestamp, row.id.toString() in selected).takeIf(::include)
            }
        } else {
            resolve(matches.map { it.id }) { detail ->
                detail.display(now(), detail.deal.id.toString() in selected, filter).summary.takeIf(::include)
            }
        }
        if (observation) return summaries.sortedBy { it.title }
        return when (filter.sortMode) {
            OfferSortMode.LOWEST_TOTAL_PRICE -> summaries.sortedBy { it.lowestInStockPrice }
            OfferSortMode.LOWEST_DAILY_PRICE -> summaries.sortedBy {
                if (it.hasDailyPrice) it.dailyEquivalentPrice else Double.POSITIVE_INFINITY
            }
            OfferSortMode.TRUSTED_DEFAULT -> summaries.sortedWith(
                compareBy<OfferSummary> { it.referenceOnly }.thenBy { it.verifiedMinutesAgo }
                    .thenBy { it.lowestInStockPrice },
            )
        }
    }

    suspend fun detail(id: String): OfferDetail =
        detailRow(id.spuId()).display(now(), visibleFavorites().any { it.target == id })

    suspend fun history(id: String): PriceHistorySeries? {
        val sid = id.spuId()
        // History points have no per-quote source identifiers with which to filter a mixed SPU.
        val row = detailRow(sid)
        if (row.containsObservation) return null
        val history = row.history
        check(history.spuId == sid) { "历史价格与商品不匹配" }
        return history.display()
    }

    suspend fun toggle(id: String): Boolean {
        val sid = id.spuId().toString()
        val optimistic = synchronized(pendingFavorites) {
            val queue = pendingFavorites.getOrPut(sid) { mutableListOf() }
            val selected = queue.lastOrNull()?.added ?: favorites.snapshot()?.any { it.target == sid }
            PendingFavorite(added = selected != true, known = selected != null).also { queue.add(it) }
        }
        revision.update { it + 1 }
        try {
            return toggleLock.withLock {
                val rows = favoriteRows()
                val old = rows.firstOrNull { it.target == sid }
                // A prior queued write may have failed. Honor the latest tap's desired state.
                if (optimistic.known && optimistic.added == (old != null)) return@withLock optimistic.added
                val confirmed = if (old == null) {
                    rows + api.send<FavoriteDto>(
                        "/v1/favorites",
                        buildJsonObject {
                            put("target_type", "spu")
                            put("target_id", sid)
                            put("target_price_cents", JsonNull)
                        },
                    )
                } else {
                    api.send<OkDto>("/v1/favorites?id=${old.id}", method = "DELETE").requireSuccess()
                    rows.filterNot { it.id == old.id }
                }
                favorites.replace(confirmed)
                changes.invalidate()
                old == null
            }
        } finally {
            val latest = synchronized(pendingFavorites) {
                val queue = pendingFavorites.getValue(sid)
                val pendingFavorite = queue.last()
                queue.remove(optimistic)
                if (queue.isEmpty()) pendingFavorites.remove(sid)
                pendingFavorite === optimistic
            }
            if (latest) revision.update { it + 1 }
        }
    }

    suspend fun watchlist(): List<FavoriteOfferItem> {
        val rows = visibleFavorites().associateBy { it.target }
        if (rows.isEmpty()) return emptyList()
        val pending = synchronized(pendingFavorites) { pendingFavorites.isNotEmpty() }
        val deltas = (if (pending) changes.snapshot().orEmpty()
            else changes.get { api.pages<ChangeDto>("/v1/favorites/changes") }).associateBy { it.id }
        return resolve(rows.keys.mapNotNull { it.toLongOrNull()?.takeIf { id -> id > 0 } }) { detail ->
            val summary = detail.display(now(), true).summary
            val row = rows[summary.spuId] ?: return@resolve null
            // current_cents is a daily low, not necessarily the current eligible price.
            val previous = deltas[row.id]?.previous?.takeUnless { detail.containsObservation }?.yuan()
            FavoriteOfferItem(
                summary = summary,
                savedBaselinePrice = previous,
                baselineLabel = "上期日低",
                priceDelta = if (previous == null || !summary.hasCurrentPrice) null
                    else summary.lowestInStockPrice - previous,
            )
        }
    }

    suspend fun invalidateDetail(id: String) {
        synchronized(details) { details[id.spuId()] }?.invalidate()
    }

    enum class RefreshTarget { WATCHLIST, MARKET, STUDENT_PERKS }

    // Drop short-lived snapshots, not HTTP validators. The restarted subscriptions
    // revalidate with the server (including 304s), even on a second pull within 120s.
    suspend fun refresh(target: RefreshTarget = RefreshTarget.WATCHLIST) {
        if (target == RefreshTarget.STUDENT_PERKS) {
            studentPerks.invalidate()
            return
        }
        favorites.invalidate()
        changes.invalidate()
        deals.invalidate()
        highRisk.invalidate()
        synchronized(details) { details.clear() }
        if (target == RefreshTarget.WATCHLIST) watchlist()
        revision.update { it + 1 }
    }

    suspend fun relays(featured: Boolean): List<RelaySite> {
        val view = if (featured) "curated" else "lowest"
        return api.pages<SiteDto>("/v1/relay/sites?view=$view")
            .filter { it.fresh && !it.sponsored && !it.selfOperated }
            .map { it.display() }
    }

    suspend fun benchmarks(): List<OfficialPriceBenchmark> = coroutineScope {
        // Older servers only expose model pricing. Keep USD subscriptions in
        // a separate namespace and never use them to fill missing CNY values.
        val subscriptions = async {
            try {
                api.get<List<SubscriptionDto>>("/v1/benchmarks")
                    .mapNotNull { it.display() }.distinctBy { it.id }
            } catch (e: ServiceError) {
                if (e.status == 404) emptyList() else throw e
            }
        }
        val models = api.get<PageDto<SearchDto>>("/v1/search?q=&limit=50").items
            .filter { it.type == "model" && it.key.isNotBlank() && '/' !in it.key && it.key !in listOf(".", "..") }
            .distinctBy { it.key }.take(6)
        val modelPrices = models.map { model -> async {
            val rank = slots.withPermit { api.get<RankingDto>("/v1/relay/models/${encode(model.key)}") }
            val price = rank.input?.yuan() ?: return@async null
            OfficialPriceBenchmark(
                model.key, model.name, "模型 API", money(price), "官方输入参考价",
                "每百万输入 token，人民币", "API 定价",
            )
        } }.awaitAll().filterNotNull()
        (subscriptions.await() + modelPrices).distinctBy { it.id }
    }

    fun lifeDeals() = try {
        api.get<PageDto<LifeDealDto>>("/v1/life-deals").items
            .mapNotNull { it.display() }.distinctBy { it.id }
    } catch (e: ServiceError) {
        if (e.status != 404) throw e
        throw ServiceError(404, "当前服务器暂不支持生活优惠")
    }

    suspend fun orders() = api.pages<LedgerDto>("/v1/ledger").map { it.display(now()) }

    suspend fun sourceStatus(force: Boolean = false) =
        sources.get(force) { api.get<List<SourceDto>>("/v1/meta/sources") }.map { it.display() }

    suspend fun perks(status: EligibilityStatus?, category: String): List<StudentPerk> {
        val all = studentPerks.get {
            api.get<LibraryDto>("/v1/student-perks").perks.distinctBy { it.key }
        }
        perkCount = all.size
        return all.map { it.display(now()) }.filter {
            (status == null || status == it.eligibilityStatus) && (category == "全部" || category == it.category)
        }
    }
}

/** An empty origin alone selects fixtures. Offline/error/401 on a configured origin never does. */
@OptIn(ExperimentalCoroutinesApi::class)
internal class MarketRepository(
    private val scope: StateFlow<ServerScope>,
) : PriceRepository, StudentPerkRepository {
    private val demo by lazy { FakePriceRepository() }
    private val catalog by lazy { FakeStudentPerkRepository() }
    override val isDemo: Boolean get() = scope.value.demo
    override val totalCatalogCount: Int
        get() = if (isDemo) catalog.totalCatalogCount else scope.value.market?.perkCount ?: 0

    private fun <T> route(
        empty: T,
        local: () -> Flow<T>,
        remote: RemoteMarket.() -> Flow<T>,
    ): Flow<T> = scope.flatMapLatest { route ->
        when {
            route.demo -> local()
            route.market == null -> flowOf(empty)
            else -> remote(route.market).flowOn(Dispatchers.IO)
        }
    }

    private suspend fun <T> write(
        local: suspend () -> Result<T>,
        action: suspend RemoteMarket.() -> T,
    ): Result<T> {
        val route = scope.value
        if (route.demo) return local()
        return ioResult { action(checkNotNull(route.market) { "请先登录" }) }
    }

    override fun observeOffers(query: String, filter: OfferFilterState) =
        route(emptyList(), { demo.observeOffers(query, filter) }) {
            revision.map { offers(query, filter) }
        }

    override fun observeOfferDetail(spuId: String): Flow<OfferDetail?> =
        route(null, { demo.observeOfferDetail(spuId) }) { revision.map { detail(spuId) } }

    override fun observePriceHistory(spuId: String): Flow<PriceHistorySeries?> =
        route(null, { demo.observePriceHistory(spuId) }) { flow { emit(history(spuId)) } }

    override suspend fun toggleFavorite(spuId: String) =
        write({ demo.toggleFavorite(spuId) }) { toggle(spuId) }

    override fun observeFavoritesWithPriceDelta() =
        route(emptyList(), { demo.observeFavoritesWithPriceDelta() }) { revision.map { watchlist() } }

    override suspend fun refreshFavoritesSnapshot() =
        write({ demo.refreshFavoritesSnapshot() }) { refresh() }

    override suspend fun refreshOfferDetail(spuId: String) =
        write({ demo.refreshOfferDetail(spuId) }) { invalidateDetail(spuId) }

    override suspend fun refreshMarket() =
        write({ demo.refreshFavoritesSnapshot() }) { refresh(RemoteMarket.RefreshTarget.MARKET) }

    override suspend fun refreshStudentPerks() =
        write({ catalog.refreshStudentPerks() }) { refresh(RemoteMarket.RefreshTarget.STUDENT_PERKS) }

    override fun observeRelaySites(onlyFeatured: Boolean) =
        route(emptyList(), { demo.observeRelaySites(onlyFeatured) }) { flow { emit(relays(onlyFeatured)) } }

    override fun observeOfficialPriceBenchmarks() =
        route(emptyList(), { demo.observeOfficialPriceBenchmarks() }) { flow { emit(benchmarks()) } }

    override fun observeLifeDeals() =
        route(emptyList(), { demo.observeLifeDeals() }) { flow { emit(lifeDeals()) } }

    override fun observePurchasedOrders(): Flow<List<PurchasedOrderItem>> =
        route(emptyList(), { demo.observePurchasedOrders() }) { flow { emit(orders()) } }

    override fun observeSourceLatencies(): Flow<List<SourceLatencyItem>> =
        route(emptyList(), { demo.observeSourceLatencies() }) { sourceRevision.map { sourceStatus() } }

    override suspend fun pingAllSources() = write({ demo.pingAllSources() }) {
        sourceStatus(force = true)
        sourceRevision.update { it + 1 }
    }

    override fun observeStudentPerks(statusFilter: EligibilityStatus?, categoryFilter: String) =
        route(emptyList(), { catalog.observeStudentPerks(statusFilter, categoryFilter) }) {
            flow { emit(perks(statusFilter, categoryFilter)) }
        }
}
