package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.EligibilityStatus
import com.example.data.model.StudentPerk
import com.example.data.repository.StudentPerkRepository
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class StudentPerksUiState(
    val totalCatalogCount: Int = 0,
    val selectedStatus: EligibilityStatus? = null,
    val selectedCategory: String = "全部",
    val perks: List<StudentPerk> = emptyList(),
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val errorMessage: String? = null,
)

@OptIn(ExperimentalCoroutinesApi::class)
class StudentPerksViewModel(
    private val studentPerkRepository: StudentPerkRepository,
) : ViewModel() {

    private val statusFlow = MutableStateFlow<EligibilityStatus?>(null)
    private val categoryFlow = MutableStateFlow("全部")
    private val retryTrigger = MutableStateFlow(0)

    private val _uiState = MutableStateFlow(
        StudentPerksUiState(totalCatalogCount = studentPerkRepository.totalCatalogCount),
    )
    val uiState: StateFlow<StudentPerksUiState> = _uiState.asStateFlow()

    init {
        observePerks()
    }

    private fun observePerks() {
        viewModelScope.launch {
            retryTrigger.collectLatest { pass ->
                if (pass != 0) {
                    studentPerkRepository.refreshStudentPerks().onFailure {
                        showError(it)
                        return@collectLatest
                    }
                }
                combine(statusFlow, categoryFlow) { status, category ->
                    status to category
                }.flatMapLatest { (status, category) ->
                    studentPerkRepository.observeStudentPerks(status, category).catch { showError(it) }
                }.collect { perks ->
                    _uiState.update {
                        it.copy(
                            perks = perks,
                            totalCatalogCount = studentPerkRepository.totalCatalogCount,
                            isLoading = false,
                            isRefreshing = false,
                            errorMessage = null,
                        )
                    }
                }
            }
        }
    }

    private fun showError(err: Throwable) {
        _uiState.update {
            it.copy(isLoading = false, isRefreshing = false, errorMessage = err.message ?: "加载学生优惠库失败，请重试")
        }
    }

    fun selectStatus(status: EligibilityStatus?) {
        statusFlow.value = status
        _uiState.update { it.copy(selectedStatus = status) }
    }

    fun selectCategory(category: String) {
        categoryFlow.value = category
        _uiState.update { it.copy(selectedCategory = category) }
    }

    fun resetFilters() {
        statusFlow.value = null
        categoryFlow.value = "全部"
        _uiState.update { it.copy(selectedStatus = null, selectedCategory = "全部") }
    }

    fun refresh() {
        if (_uiState.value.isRefreshing) return
        _uiState.update { it.copy(isRefreshing = true) }
        retryTrigger.update { it + 1 }
    }

    fun retry() {
        if (_uiState.value.isRefreshing) return
        _uiState.update { it.copy(isLoading = true, errorMessage = null) }
        retryTrigger.update { it + 1 }
    }

    companion object {
        fun factory(studentPerkRepository: StudentPerkRepository): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    return StudentPerksViewModel(studentPerkRepository) as T
                }
            }
    }
}
