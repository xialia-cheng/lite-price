package com.example.viewmodel

import kotlinx.coroutines.CancellationException
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.LifeDeal
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSummary
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PriceHistorySeries
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.SourceLatencyItem
import com.example.data.model.isNear30dLow
import com.example.data.repository.PriceRepository
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class LifeDealsState(
    val items: List<LifeDeal> = emptyList(),
    val loading: Boolean = true,
    val error: String? = null,
)

internal enum class QuickFeed { WATCHLIST, OFFERS, HISTORY, BENCHMARKS, ORDERS, SOURCES }

data class QuickTabsUiState(
    val atlasId: String? = null,
    val history: PriceHistorySeries? = null,
    val favorites: List<FavoriteOfferItem> = emptyList(),
    val lowPriceOffers: List<OfferSummary> = emptyList(),
    val membershipOffers: List<OfferSummary> = emptyList(),
    val officialBenchmarks: List<OfficialPriceBenchmark> = emptyList(),
    val purchasedOrders: List<PurchasedOrderItem> = emptyList(),
    val sourceLatencies: List<SourceLatencyItem> = emptyList(),
    val isPingingSources: Boolean = false,
    val watchlistError: String? = null,
    val offersError: String? = null,
    val historyError: String? = null,
    val benchmarksError: String? = null,
    val ordersError: String? = null,
    val sourcesError: String? = null,
) {
    internal fun withError(feed: QuickFeed, message: String) = when (feed) {
        QuickFeed.WATCHLIST -> copy(watchlistError = message)
        QuickFeed.OFFERS -> copy(offersError = message)
        QuickFeed.HISTORY -> copy(historyError = message)
        QuickFeed.BENCHMARKS -> copy(benchmarksError = message)
        QuickFeed.ORDERS -> copy(ordersError = message)
        QuickFeed.SOURCES -> copy(sourcesError = message)
    }
}

class QuickTabViewModel(
    private val priceRepository: PriceRepository,
) : ViewModel() {

    val isDemo: Boolean get() = priceRepository.isDemo
    private val _uiState = MutableStateFlow(QuickTabsUiState())
    val uiState: StateFlow<QuickTabsUiState> = _uiState.asStateFlow()

    // Only fetch while this screen is observed. A feed outage must not
    // replace the watchlist, price atlas or other shared quick-tab state.
    private val lifeRefresh = MutableStateFlow(0L)
    @OptIn(ExperimentalCoroutinesApi::class)
    val lifeDeals = lifeRefresh.flatMapLatest {
        priceRepository.observeLifeDeals()
            .map { items -> LifeDealsState(items, loading = false) }
            .onStart { emit(LifeDealsState()) }
            .catch { e ->
                if (e is CancellationException) throw e
                emit(LifeDealsState(loading = false, error = e.message ?: "生活优惠加载失败"))
            }
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), LifeDealsState())

    fun refreshLifeDeals() = lifeRefresh.update { it + 1 }

    // Keep an error visible until that same feed succeeds. Other active observers must
    // neither clear the error nor restart their requests in response to its retry.
    private val retries = QuickFeed.entries.associateWith { MutableStateFlow(0L) }

    private fun observeWithRetry(feed: QuickFeed, block: suspend () -> Unit) = viewModelScope.launch {
        retries.getValue(feed).collectLatest {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _uiState.update { it.withError(feed, e.message ?: "读取失败，请重试") }
            }
        }
    }

    internal fun retry(feed: QuickFeed) = retries.getValue(feed).update { it + 1 }

    private var historyJob: Job? = null
    private var offersJob: Job? = null

    fun selectAtlas(spuId: String?) {
        if (spuId == uiState.value.atlasId) return
        historyJob?.cancel()
        _uiState.update { it.copy(atlasId = spuId, history = null, historyError = null) }
        if (spuId == null) return
        historyJob = observeWithRetry(QuickFeed.HISTORY) {
            priceRepository.observePriceHistory(spuId)
                .collect { history -> _uiState.update { it.copy(history = history, historyError = null) } }
        }
    }

    init {
        observeAllQuickStreams()
    }

    private fun observeAllQuickStreams() {
        observeWithRetry(QuickFeed.WATCHLIST) {
            priceRepository.observeFavoritesWithPriceDelta()
                .collect { favs -> _uiState.update { it.copy(favorites = favs, watchlistError = null) } }
        }

        ensureOffersObserved()
    }

    // A failed upstream flow completes after catch. Reattach on the next home pull
    // so the unfiltered membership count can recover without restarting the app.
    fun ensureOffersObserved() {
        if (offersJob?.isActive == true) {
            if (uiState.value.offersError != null) retry(QuickFeed.OFFERS)
            return
        }
        offersJob = observeWithRetry(QuickFeed.OFFERS) {
            priceRepository.observeOffers(query = "", filter = OfferFilterState())
                .collect { offers ->
                    val available = offers.filter { it.inStockChannelCount > 0 }
                    if (available.none { it.spuId == uiState.value.atlasId }) {
                        selectAtlas(available.firstOrNull()?.spuId)
                    }
                    val curatedLow = available.filter { it.isNear30dLow }
                        .sortedBy { it.lowestInStockPrice / (it.history30dLowPrice ?: 1.0).coerceAtLeast(1.0) }
                    _uiState.update {
                        it.copy(
                            membershipOffers = available,
                            lowPriceOffers = curatedLow,
                            offersError = null,
                        )
                    }
                }
        }
    }

    private var benchmarkJob: Job? = null
    private var ordersJob: Job? = null
    private var sourcesJob: Job? = null

    fun loadBenchmarks() {
        benchmarkJob?.cancel()
        benchmarkJob = observeWithRetry(QuickFeed.BENCHMARKS) {
            priceRepository.observeOfficialPriceBenchmarks()
                .collect { items -> _uiState.update { it.copy(officialBenchmarks = items, benchmarksError = null) } }
        }
    }

    fun loadOrders() {
        ordersJob?.cancel()
        ordersJob = observeWithRetry(QuickFeed.ORDERS) {
            priceRepository.observePurchasedOrders()
                .collect { orders -> _uiState.update { it.copy(purchasedOrders = orders, ordersError = null) } }
        }
    }

    fun loadSources() {
        sourcesJob?.cancel()
        sourcesJob = observeWithRetry(QuickFeed.SOURCES) {
            priceRepository.observeSourceLatencies()
                .collect { latencies -> _uiState.update { it.copy(sourceLatencies = latencies, sourcesError = null) } }
        }
    }

    internal fun toggleFavorite(spuId: String, feed: QuickFeed = QuickFeed.OFFERS) {
        viewModelScope.launch {
            try {
                priceRepository.toggleFavorite(spuId).getOrThrow()
            } catch (e: Throwable) {
                if (e is CancellationException) throw e
                _uiState.update { it.withError(feed, e.message ?: "收藏状态更新失败") }
            }
        }
    }

    fun pingAllSources() {
        if (_uiState.value.isPingingSources) return
        viewModelScope.launch {
            _uiState.update { it.copy(isPingingSources = true) }
            try {
                priceRepository.pingAllSources().getOrThrow()
                if (_uiState.value.sourcesError != null) retry(QuickFeed.SOURCES)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _uiState.update { it.copy(sourcesError = e.message ?: "刷新数据源失败") }
            } finally {
                _uiState.update { it.copy(isPingingSources = false) }
            }
        }
    }

    companion object {
        fun factory(priceRepository: PriceRepository): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    return QuickTabViewModel(priceRepository) as T
                }
            }
    }
}
