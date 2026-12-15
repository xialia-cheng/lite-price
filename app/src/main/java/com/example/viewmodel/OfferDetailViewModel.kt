package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.OfferDetail
import com.example.data.model.PriceHistorySeries
import com.example.data.repository.PriceRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

data class OfferDetailUiState(
    val history: PriceHistorySeries? = null,
    val detail: OfferDetail? = null,
    val isLoading: Boolean = true,
    val isTogglingFavorite: Boolean = false,
    val errorMessage: String? = null,
    val snackbarMessage: String? = null,
)

class OfferDetailViewModel(
    private val spuId: String,
    private val priceRepository: PriceRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(OfferDetailUiState())
    val uiState: StateFlow<OfferDetailUiState> = _uiState.asStateFlow()

    private var detailJob: Job? = null
    private var historyJob: Job? = null
    private var refreshJob: Job? = null

    init { restartDetail(false) }

    fun loadDetail() = restartDetail(true)

    private fun restartDetail(refresh: Boolean) {
        detailJob?.cancel()
        historyJob?.cancel()
        refreshJob?.cancel()
        refreshJob = viewModelScope.launch {
            if (refresh) {
                _uiState.update { it.copy(isLoading = true, errorMessage = null) }
                val failure = priceRepository.refreshOfferDetail(spuId).exceptionOrNull()
                if (failure is CancellationException) throw failure
                if (failure != null) {
                    _uiState.update { it.copy(isLoading = false, errorMessage = failure.message ?: "无法刷新详情") }
                    return@launch
                }
            }
            observeDetail()
        }
    }

    private fun observeDetail() {
        historyJob = viewModelScope.launch {
            priceRepository.observePriceHistory(spuId)
                .catch { e ->
                    if (e is CancellationException) throw e
                    _uiState.update { it.copy(snackbarMessage = e.message ?: "价格图谱暂不可用") }
                    emit(null)
                }
                .collect { history -> _uiState.update { it.copy(history = history) } }
        }
        detailJob = viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            priceRepository.observeOfferDetail(spuId)
                .catch { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            errorMessage = err.message ?: "无法加载商品详情，请点击重试",
                        )
                    }
                }
                .collect { detail ->
                    if (detail == null) {
                        _uiState.update {
                            it.copy(
                                isLoading = false,
                                detail = null,
                                errorMessage = "未找到对应商品（$spuId）",
                            )
                        }
                    } else {
                        _uiState.update {
                            it.copy(
                                detail = detail,
                                isLoading = false,
                                errorMessage = null,
                            )
                        }
                    }
                }
        }
    }

    fun toggleFavorite() {
        if (_uiState.value.isTogglingFavorite) return
        viewModelScope.launch {
            _uiState.update { it.copy(isTogglingFavorite = true) }
            try {
                priceRepository.toggleFavorite(spuId).getOrThrow()
            } catch (c: CancellationException) {
                throw c
            } catch (t: Exception) {
                _uiState.update { it.copy(snackbarMessage = t.message ?: "收藏状态更新失败") }
            } finally {
                _uiState.update { it.copy(isTogglingFavorite = false) }
            }
        }
    }

    fun clearSnackbar(message: String) {
        _uiState.update { if (it.snackbarMessage == message) it.copy(snackbarMessage = null) else it }
    }

    companion object {
        fun factory(spuId: String, priceRepository: PriceRepository): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    return OfferDetailViewModel(spuId, priceRepository) as T
                }
            }
    }
}
