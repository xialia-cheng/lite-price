package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSummary
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PriceHistorySeries
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.SourceLatencyItem
import com.example.data.model.isNear30dLow
import com.example.data.repository.PriceRepository
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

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
    val errorMessage: String? = null,
)

class QuickTabViewModel(
    private val priceRepository: PriceRepository,
) : ViewModel() {

    val isDemo: Boolean get() = priceRepository.isDemo
    private val _uiState = MutableStateFlow(QuickTabsUiState())
    val uiState: StateFlow<QuickTabsUiState> = _uiState.asStateFlow()

    private var historyJob: Job? = null
    private var offersJob: Job? = null

    fun selectAtlas(spuId: String?) {
        if (spuId == uiState.value.atlasId) return
        historyJob?.cancel()
        _uiState.update { it.copy(atlasId = spuId, history = null) }
        if (spuId == null) return
        historyJob = viewModelScope.launch {
            priceRepository.observePriceHistory(spuId)
                .catch { emit(null) }
                .collect { history -> _uiState.update { it.copy(history = history) } }
        }
    }

    init {
        observeAllQuickStreams()
    }

    private fun observeAllQuickStreams() {
        viewModelScope.launch {
            priceRepository.observeFavoritesWithPriceDelta()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { favs -> _uiState.update { it.copy(favorites = favs) } }
        }

        ensureOffersObserved()
    }

    // A failed upstream flow completes after catch. Reattach on the next home pull
    // so the unfiltered membership count can recover without restarting the app.
    fun ensureOffersObserved() {
        if (offersJob?.isActive == true) return
        offersJob = viewModelScope.launch {
            priceRepository.observeOffers(query = "", filter = OfferFilterState())
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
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
        benchmarkJob = viewModelScope.launch {
            priceRepository.observeOfficialPriceBenchmarks()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { items -> _uiState.update { it.copy(officialBenchmarks = items) } }
        }
    }

    fun loadOrders() {
        ordersJob?.cancel()
        ordersJob = viewModelScope.launch {
            priceRepository.observePurchasedOrders()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { orders -> _uiState.update { it.copy(purchasedOrders = orders) } }
        }
    }

    fun loadSources() {
        sourcesJob?.cancel()
        sourcesJob = viewModelScope.launch {
            priceRepository.observeSourceLatencies()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { latencies -> _uiState.update { it.copy(sourceLatencies = latencies) } }
        }
    }

    fun toggleFavorite(spuId: String) {
        viewModelScope.launch {
            try {
                priceRepository.toggleFavorite(spuId).getOrThrow()
            } catch (e: Throwable) {
                _uiState.update { it.copy(errorMessage = e.message ?: "收藏状态更新失败") }
            }
        }
    }

    fun pingAllSources() {
        if (_uiState.value.isPingingSources) return
        viewModelScope.launch {
            _uiState.update { it.copy(isPingingSources = true) }
            try {
                priceRepository.pingAllSources().onFailure { e ->
                    _uiState.update { it.copy(errorMessage = e.message ?: "刷新数据源失败") }
                }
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
