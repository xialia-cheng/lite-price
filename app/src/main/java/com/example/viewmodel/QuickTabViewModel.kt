package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSummary
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.SourceLatencyItem
import com.example.data.repository.PriceRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class QuickTabsUiState(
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

    private val _uiState = MutableStateFlow(QuickTabsUiState())
    val uiState: StateFlow<QuickTabsUiState> = _uiState.asStateFlow()

    init {
        observeAllQuickStreams()
    }

    private fun observeAllQuickStreams() {
        viewModelScope.launch {
            priceRepository.observeFavoritesWithPriceDelta()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { favs -> _uiState.update { it.copy(favorites = favs) } }
        }

        viewModelScope.launch {
            priceRepository.observeOffers(query = "", filter = OfferFilterState())
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { offers ->
                    val curatedLow = offers.filter {
                        !it.isNonStandard && it.lowestInStockPrice <= it.history30dLowPrice * 1.08
                    }.sortedBy { it.lowestInStockPrice / it.history30dLowPrice.coerceAtLeast(1.0) }
                    _uiState.update {
                        it.copy(
                            membershipOffers = offers,
                            lowPriceOffers = curatedLow,
                        )
                    }
                }
        }

        viewModelScope.launch {
            priceRepository.observeOfficialPriceBenchmarks()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { items -> _uiState.update { it.copy(officialBenchmarks = items) } }
        }

        viewModelScope.launch {
            priceRepository.observePurchasedOrders()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { orders -> _uiState.update { it.copy(purchasedOrders = orders) } }
        }

        viewModelScope.launch {
            priceRepository.observeSourceLatencies()
                .catch { e -> _uiState.update { it.copy(errorMessage = e.message) } }
                .collect { latencies -> _uiState.update { it.copy(sourceLatencies = latencies) } }
        }
    }

    fun toggleFavorite(spuId: String) {
        viewModelScope.launch {
            try {
                priceRepository.toggleFavorite(spuId)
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
                priceRepository.pingAllSources()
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
