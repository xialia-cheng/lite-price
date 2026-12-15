package com.example.viewmodel

import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.stateIn
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSortMode
import com.example.data.model.OfferSummary
import com.example.data.model.RelaySite
import com.example.data.repository.PriceRepository
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class RelayCalcMode {
    FORWARD_UNIT_PRICE,
    REVERSE_TARGET_RATIO,
}

data class ModelTokenEstimate(
    val modelName: String,
    val inputRmbPerMillion: Double,
    val outputRmbPerMillion: Double,
)

data class CompareUiState(
    val selectedTabIndex: Int = 0,
    val searchQuery: String = "",
    val filter: OfferFilterState = OfferFilterState(),
    val isFilterDrawerExpanded: Boolean = false,
    val onlyFeaturedRelays: Boolean = true,
    val offers: List<OfferSummary> = emptyList(),
    val relaySites: List<RelaySite> = emptyList(),
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val errorMessage: String? = null,
    val relayError: String? = null,
    // Bidirectional Relay Ratio Calculator
    val calculatorExpanded: Boolean = true,
    val calcMode: RelayCalcMode = RelayCalcMode.FORWARD_UNIT_PRICE,
    val rechargeRateInput: String = "1.85",
    val groupRatioInput: String = "1.0",
    val budgetRmbInput: String = "100",
    val monthlyUsdInput: String = "50",
) {
    val computedForwardEffectiveRatio: Double
        get() {
            val rate = rechargeRateInput.toDoubleOrNull()?.coerceAtLeast(0.0) ?: 0.0
            val rawGroup = groupRatioInput.toDoubleOrNull() ?: 1.0
            val effectiveGroup = if (rawGroup <= 0.0) 1.0 else rawGroup
            return rate * effectiveGroup
        }

    val forwardModelEstimates: List<ModelTokenEstimate>
        get() {
            val ratio = computedForwardEffectiveRatio
            return listOf(
                ModelTokenEstimate("Claude Sonnet", 3.0 * ratio, 15.0 * ratio),
                ModelTokenEstimate("GPT-4o", 2.5 * ratio, 10.0 * ratio),
                ModelTokenEstimate("DeepSeek-V3", 0.27 * ratio, 1.10 * ratio),
            )
        }

    val computedReverseMaxRatio: Double?
        get() {
            val budget = budgetRmbInput.toDoubleOrNull() ?: return null
            val usd = monthlyUsdInput.toDoubleOrNull() ?: return null
            if (budget <= 0.0 || usd <= 0.0) return null
            return budget / usd
        }
}

@OptIn(ExperimentalCoroutinesApi::class, FlowPreview::class)
class CompareViewModel(
    private val priceRepository: PriceRepository,
) : ViewModel() {

    val isDemo: Boolean get() = priceRepository.isDemo
    private val queryFlow = MutableStateFlow("")
    private val settledQuery = queryFlow.debounce(200).stateIn(viewModelScope, SharingStarted.Eagerly, "")
    private val filterFlow = MutableStateFlow(OfferFilterState())
    private val featuredOnlyFlow = MutableStateFlow(true)
    private val retryTrigger = MutableStateFlow(0)

    private val _uiState = MutableStateFlow(CompareUiState())
    val uiState: StateFlow<CompareUiState> = _uiState.asStateFlow()

    init {
        observeMarketStreams()
    }

    private fun observeMarketStreams() {
        viewModelScope.launch {
            // Cancel the previous subscriptions before invalidating the shared market.
            // A late reply from the previous pass must not dismiss the new indicator.
            retryTrigger.collectLatest { pass ->
                if (pass != 0) {
                    priceRepository.refreshMarket().onFailure { err ->
                        val message = err.message ?: "刷新行情失败，请重试"
                        _uiState.update {
                            it.copy(isLoading = false, isRefreshing = false, errorMessage = message, relayError = message)
                        }
                        return@collectLatest
                    }
                }
                collectMarket()
            }
        }
    }

    private fun <T> Flow<T>.results(): Flow<Result<T>> =
        map { Result.success(it) }.catch { emit(Result.failure(it)) }

    // Both feeds may stay subscribed indefinitely. Wait for a value or error
    // from each, not completion, and leave the previous content visible meanwhile.
    private suspend fun collectMarket() = coroutineScope {
        var awaitingOffers = true
        var awaitingRelays = true
        launch {
            combine(settledQuery, filterFlow) { query, filter -> query to filter }
                .flatMapLatest { (query, filter) -> priceRepository.observeOffers(query, filter).results() }
                .collect { result ->
                    awaitingOffers = false
                    _uiState.update {
                        it.copy(
                            offers = result.getOrNull() ?: it.offers,
                            isLoading = false,
                            isRefreshing = it.isRefreshing && awaitingRelays,
                            errorMessage = result.exceptionOrNull()?.let { err -> err.message ?: "加载比价列表失败，请重试" },
                        )
                    }
                }
        }
        launch {
            featuredOnlyFlow
                .flatMapLatest { featured -> priceRepository.observeRelaySites(onlyFeatured = featured).results() }
                .collect { result ->
                    awaitingRelays = false
                    _uiState.update {
                        it.copy(
                            relaySites = result.getOrNull() ?: it.relaySites,
                            isRefreshing = it.isRefreshing && awaitingOffers,
                            relayError = result.exceptionOrNull()?.let { err -> err.message ?: "加载中转站倍率榜失败，请重试" },
                        )
                    }
                }
        }
    }

    fun selectTab(index: Int) {
        val target = index.coerceIn(0, 1)
        _uiState.update {
            it.copy(
                selectedTabIndex = target,
                isFilterDrawerExpanded = if (target == 1) false else it.isFilterDrawerExpanded,
            )
        }
    }

    fun updateSearchQuery(query: String) {
        queryFlow.value = query
        _uiState.update { it.copy(searchQuery = query) }
    }

    fun toggleFilterDrawer() {
        if (_uiState.value.selectedTabIndex != 0) return
        _uiState.update { it.copy(isFilterDrawerExpanded = !it.isFilterDrawerExpanded) }
    }

    fun collapseFilterDrawer() {
        _uiState.update { it.copy(isFilterDrawerExpanded = false) }
    }

    fun selectCategory(category: String) {
        updateFilter(filterFlow.value.copy(category = category))
    }

    fun selectDeliveryType(deliveryType: String?) {
        updateFilter(filterFlow.value.copy(deliveryType = deliveryType))
    }

    fun selectSortMode(sortMode: OfferSortMode) {
        updateFilter(filterFlow.value.copy(sortMode = sortMode))
    }

    fun setHideNonStandard(enabled: Boolean) {
        updateFilter(filterFlow.value.copy(hideNonStandard = enabled))
    }

    fun setOnlyVerified24h(enabled: Boolean) {
        updateFilter(filterFlow.value.copy(onlyVerified24h = enabled))
    }

    fun updateFilter(filter: OfferFilterState) {
        filterFlow.value = filter
        _uiState.update { it.copy(filter = filter) }
    }

    fun resetDrawerFilters() {
        val currentCategory = filterFlow.value.category
        updateFilter(OfferFilterState(category = currentCategory))
    }

    fun resetAllFilters() {
        queryFlow.value = ""
        val clean = OfferFilterState()
        filterFlow.value = clean
        _uiState.update {
            it.copy(
                searchQuery = "",
                filter = clean,
            )
        }
    }

    fun toggleFavorite(spuId: String) {
        viewModelScope.launch {
            try {
                priceRepository.toggleFavorite(spuId).getOrThrow()
            } catch (err: Throwable) {
                _uiState.update { it.copy(errorMessage = err.message ?: "更新收藏状态失败") }
            }
        }
    }

    fun setOnlyFeaturedRelays(onlyFeatured: Boolean) {
        featuredOnlyFlow.value = onlyFeatured
        _uiState.update { it.copy(onlyFeaturedRelays = onlyFeatured) }
    }

    fun toggleCalculatorExpanded() {
        _uiState.update { it.copy(calculatorExpanded = !it.calculatorExpanded) }
    }

    fun setCalculatorMode(mode: RelayCalcMode) {
        _uiState.update { it.copy(calcMode = mode) }
    }

    fun updateRechargeRateInput(value: String) {
        _uiState.update { it.copy(rechargeRateInput = sanitizeDecimalInput(value)) }
    }

    fun updateGroupRatioInput(value: String) {
        _uiState.update { it.copy(groupRatioInput = sanitizeDecimalInput(value)) }
    }

    fun updateBudgetRmbInput(value: String) {
        _uiState.update { it.copy(budgetRmbInput = sanitizeDecimalInput(value)) }
    }

    fun updateMonthlyUsdInput(value: String) {
        _uiState.update { it.copy(monthlyUsdInput = sanitizeDecimalInput(value)) }
    }

    fun refresh() {
        if (_uiState.value.isRefreshing) return
        _uiState.update { it.copy(isRefreshing = true) }
        retryTrigger.update { it + 1 }
    }

    fun retry() {
        if (_uiState.value.isRefreshing) return
        _uiState.update { it.copy(isLoading = true, errorMessage = null, relayError = null) }
        retryTrigger.update { it + 1 }
    }

    private fun sanitizeDecimalInput(raw: String): String {
        val filtered = raw.filter { it.isDigit() || it == '.' }
        val firstDot = filtered.indexOf('.')
        return if (firstDot == -1) {
            filtered.take(8)
        } else {
            val head = filtered.substring(0, firstDot + 1)
            val tail = filtered.substring(firstDot + 1).replace(".", "")
            (head + tail).take(8)
        }
    }

    companion object {
        fun factory(priceRepository: PriceRepository): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    return CompareViewModel(priceRepository) as T
                }
            }
    }
}
