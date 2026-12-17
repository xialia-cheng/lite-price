package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSortMode
import com.example.data.model.OfferSummary
import com.example.data.model.offerCategoryKey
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
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class RelayCalcMode {
    FORWARD_UNIT_PRICE,
    REVERSE_TARGET_RATIO,
}

enum class RelayQuickFilter(val label: String) {
    ALL("全部"),
    AVAILABLE_ONLY("仅看可用"),
    VERIFIED_ONLY("已核验倍率"),
    MOST_MODELS("模型数优先"),
}

data class ModelTokenEstimate(
    val modelName: String,
    val inputRmbPerMillion: Double,
    val outputRmbPerMillion: Double,
)

data class CompareUiState(
    val selectedTabIndex: Int = 0,
    val searchQuery: String = "",
    val relaySearchQuery: String = "",
    val relayQuickFilter: RelayQuickFilter = RelayQuickFilter.ALL,
    val filter: OfferFilterState = OfferFilterState(),
    val favoritesOnly: Boolean = false,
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

private fun String.compactSearch() = filterNot { it.isWhitespace() }.lowercase()

// The normal feed is already hydrated. Searching or switching its categories must not
// restart a remote subscription, even after the repository's short cache expires.
internal fun List<OfferSummary>.matching(
    filter: OfferFilterState,
    query: String,
    favoritesOnly: Boolean = false,
): List<OfferSummary> {
    val category = filter.category
    val term = query.compactSearch()
    val matches = filter { offer ->
        if (favoritesOnly && !offer.isFavorite) return@filter false
        val inCategory = when (category) {
            "全部", "风险观察" -> true // The risk feed is loaded separately.
            "★ 收藏" -> offer.isFavorite
            "影音办公" -> offer.category == "影音" || offer.category == "办公" // Home shortcut
            else -> offer.category.offerCategoryKey() == category.offerCategoryKey()
        }
        inCategory && (term.isEmpty() ||
            offer.title.compactSearch().contains(term) ||
            offer.category.compactSearch().contains(term) ||
            offer.specBadge.compactSearch().contains(term) ||
            offer.deliveryType?.compactSearch()?.contains(term) == true)
    }
    if (category != "全部" || filter.sortMode != OfferSortMode.TRUSTED_DEFAULT) return matches

    // Stable within each group: keep the repository's trust, freshness and price ordering.
    return matches.sortedBy { offer ->
        when (offer.category) {
            "AI订阅", "影音", "网盘", "网盘会员", "办公", "会员订阅", "生活会员", "生活" -> 0
            "域名", "游戏", "云算力" -> 2
            else -> 1
        }
    }
}

internal fun List<RelaySite>.matchingRelays(
    query: String,
    quickFilter: RelayQuickFilter,
): List<RelaySite> {
    val term = query.compactSearch()
    val filtered = filter { site ->
        val matchesQuery = term.isEmpty() ||
            site.name.compactSearch().contains(term) ||
            site.siteId.compactSearch().contains(term)
        val matchesQuickFilter = when (quickFilter) {
            RelayQuickFilter.ALL, RelayQuickFilter.MOST_MODELS -> true
            RelayQuickFilter.AVAILABLE_ONLY -> site.isAvailable
            RelayQuickFilter.VERIFIED_ONLY -> !site.isDefaultRateUnverified
        }
        matchesQuery && matchesQuickFilter
    }
    return if (quickFilter == RelayQuickFilter.MOST_MODELS) {
        filtered.sortedWith(
            compareByDescending<RelaySite> { it.supportedModelCount ?: -1 }
                .thenBy { it.effectiveRatio },
        )
    } else {
        filtered
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class CompareViewModel(
    private val priceRepository: PriceRepository,
) : ViewModel() {

    val isDemo: Boolean get() = priceRepository.isDemo
    private var candidates = emptyList<OfferSummary>()
    private var rawRelaySites = emptyList<RelaySite>()
    private var riskFeed = false

    private fun CompareUiState.withVisibleOffers(): CompareUiState {
        val visible = if ((filter.category == "风险观察") == riskFeed) {
            candidates.matching(filter, searchQuery, favoritesOnly)
        } else emptyList()
        return copy(offers = visible)
    }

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
            filterFlow.map { filter ->
                if (filter.category == "风险观察" || filter.requiresQuoteDetails) filter
                else filter.copy(category = "全部")
            }.distinctUntilChanged()
                .flatMapLatest { filter ->
                    priceRepository.observeOffers("", filter).results().map { filter to it }
                }
                .collect { (sourceFilter, result) ->
                    awaitingOffers = false
                    riskFeed = sourceFilter.category == "风险观察"
                    candidates = result.getOrNull().orEmpty()
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            isRefreshing = it.isRefreshing && awaitingRelays,
                            errorMessage = result.exceptionOrNull()?.let { err -> err.message ?: "加载比价列表失败，请重试" },
                        ).withVisibleOffers()
                    }
                }
        }
        launch {
            featuredOnlyFlow
                .flatMapLatest { featured -> priceRepository.observeRelaySites(onlyFeatured = featured).results() }
                .collect { result ->
                    awaitingRelays = false
                    result.getOrNull()?.let { rawRelaySites = it }
                    _uiState.update {
                        it.copy(
                            relaySites = rawRelaySites.matchingRelays(it.relaySearchQuery, it.relayQuickFilter),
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
        _uiState.update { it.copy(searchQuery = query).withVisibleOffers() }
    }

    fun updateRelaySearchQuery(query: String) {
        _uiState.update {
            it.copy(
                relaySearchQuery = query,
                relaySites = rawRelaySites.matchingRelays(query, it.relayQuickFilter),
            )
        }
    }

    fun selectRelayQuickFilter(quickFilter: RelayQuickFilter) {
        _uiState.update {
            it.copy(
                relayQuickFilter = quickFilter,
                relaySites = rawRelaySites.matchingRelays(it.relaySearchQuery, quickFilter),
            )
        }
    }

    fun resetRelayFilters() {
        _uiState.update {
            it.copy(
                relaySearchQuery = "",
                relayQuickFilter = RelayQuickFilter.ALL,
                relaySites = rawRelaySites.matchingRelays("", RelayQuickFilter.ALL),
            )
        }
    }

    fun toggleFilterDrawer() {
        if (_uiState.value.selectedTabIndex != 0) return
        _uiState.update { it.copy(isFilterDrawerExpanded = !it.isFilterDrawerExpanded) }
    }

    fun collapseFilterDrawer() {
        _uiState.update { it.copy(isFilterDrawerExpanded = false) }
    }

    fun openCategoryFromHome(category: String) {
        val defaults = OfferFilterState(category = category)
        _uiState.update {
            it.copy(
                selectedTabIndex = 0,
                searchQuery = "",
                favoritesOnly = false,
                isFilterDrawerExpanded = false,
                filter = defaults,
            ).withVisibleOffers()
        }
        filterFlow.value = defaults
    }

    fun openRelayTabFromHome() {
        _uiState.update {
            it.copy(
                selectedTabIndex = 1,
                isFilterDrawerExpanded = false,
                relaySearchQuery = "",
                relayQuickFilter = RelayQuickFilter.ALL,
                relaySites = rawRelaySites.matchingRelays("", RelayQuickFilter.ALL),
            )
        }
    }

    fun selectCategory(category: String) {
        updateFilter(filterFlow.value.copy(category = category))
    }

    fun toggleFavoritesOnly() {
        _uiState.update { it.copy(favoritesOnly = !it.favoritesOnly).withVisibleOffers() }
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
        _uiState.update { it.copy(filter = filter).withVisibleOffers() }
        filterFlow.value = filter
    }

    fun resetDrawerFilters() {
        val currentCategory = filterFlow.value.category
        updateFilter(OfferFilterState(category = currentCategory))
    }

    fun resetAllFilters() {
        val defaults = OfferFilterState()
        _uiState.update { it.copy(searchQuery = "", filter = defaults, favoritesOnly = false).withVisibleOffers() }
        filterFlow.value = defaults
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
