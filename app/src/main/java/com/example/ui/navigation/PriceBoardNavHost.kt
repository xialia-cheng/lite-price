@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.navigation

import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CardMembership
import androidx.compose.material.icons.rounded.CompareArrows
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Hub
import androidx.compose.material.icons.rounded.LocalOffer
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.Redeem
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.window.DialogProperties
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelStore
import androidx.lifecycle.ViewModelStoreOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.example.data.model.QuickTabId
import com.example.data.repository.AppConfigRepository
import com.example.data.repository.ServerScope
import com.example.di.AppContainer
import com.example.ui.components.AmbientBackground
import com.example.ui.components.BottomNavTab
import com.example.ui.components.FloatingGlassDock
import com.example.ui.screens.auth.ConfirmLocalDemoDialog
import com.example.ui.screens.auth.LoginScreen
import com.example.ui.screens.auth.RegisterScreen
import com.example.ui.screens.auth.ResetPasswordScreen
import com.example.ui.screens.compare.CompareScreen
import com.example.ui.screens.detail.OfferDetailScreen
import com.example.ui.screens.home.HomeCategoryTarget
import com.example.ui.screens.home.HomeHubScreen
import com.example.ui.screens.perks.StudentPerksScreen
import com.example.ui.screens.profile.AppUpdateDialog
import com.example.ui.screens.profile.ProfileScreen
import com.example.ui.screens.quick.LatencyQuickScreen
import com.example.ui.screens.quick.LifeDealsQuickScreen
import com.example.ui.screens.quick.LowPriceQuickScreen
import com.example.ui.screens.quick.MembershipQuickScreen
import com.example.ui.screens.quick.OfficialPriceQuickScreen
import com.example.ui.screens.quick.OrdersQuickScreen
import com.example.ui.screens.quick.RelayQuickScreen
import com.example.ui.screens.quick.WatchlistQuickScreen
import com.example.ui.theme.Accent
import com.example.viewmodel.AuthViewModel
import com.example.viewmodel.CompareViewModel
import com.example.viewmodel.OfferDetailViewModel
import com.example.viewmodel.ProfileViewModel
import com.example.viewmodel.QuickTabViewModel
import com.example.viewmodel.StudentPerksViewModel
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.hazeSource
import kotlinx.coroutines.launch

@Composable
fun PriceBoardApp(appContainer: AppContainer) {
    val server by appContainer.serverScope.collectAsStateWithLifecycle()
    val user by appContainer.authRepository.currentUser.collectAsStateWithLifecycle()
    if (server.restoring) {
        LaunchedEffect(appContainer) { appContainer.restoreSession() }
        return
    }
    val signedIn = if (server.demo) user != null else server.market != null
    val board = viewModel { BoardModels() }
    // Separate graphs prevent Back, restored dock tabs and existing screen state from
    // bringing a signed-out user's data back after a 401 or endpoint change.
    key(server, signedIn) {
        if (signedIn) {
            board.bind(server)
            SignedInBoard(appContainer, board)
        } else {
            board.bind(null)
            SignInGraph(appContainer)
        }
    }
}

private class BoardModels : ViewModel(), ViewModelStoreOwner {
    override val viewModelStore = ViewModelStore()
    private var owner: ServerScope? = null
    fun bind(server: ServerScope?) {
        if (owner !== server) {
            viewModelStore.clear()
            owner = server
        }
    }
    override fun onCleared() = viewModelStore.clear()
}

@Composable
private fun SignInGraph(appContainer: AppContainer) {
    val nav = rememberNavController()
    var configure by remember { mutableStateOf(false) }
    val factory = AuthViewModel.factory(appContainer.authRepository)
    // Login/registration update the session flow; only that flow can enter the signed-in graph.
    Box(Modifier.fillMaxSize()) {
        AmbientBackground(activeRoute = AppRoutes.AUTH_LOGIN, accent = Accent.YELLOW)
        NavHost(navController = nav, startDestination = AppRoutes.AUTH_LOGIN) {
            composable(AppRoutes.AUTH_LOGIN) {
                LoginScreen(
                    viewModel = viewModel(factory = factory),
                    onLoginSuccess = {},
                    onNavigateToRegister = { nav.navigate(AppRoutes.AUTH_REGISTER) },
                    onNavigateToReset = { nav.navigate(AppRoutes.AUTH_RESET_PASSWORD) },
                    onConfigureServer = { configure = true },
                )
            }
            composable(AppRoutes.AUTH_REGISTER) {
                RegisterScreen(
                    viewModel = viewModel(factory = factory),
                    onRegisterSuccess = {},
                    onBack = { nav.popBackStack() },
                )
            }
            composable(AppRoutes.AUTH_RESET_PASSWORD) {
                ResetPasswordScreen(
                    viewModel = viewModel(factory = factory),
                    onSkipToHome = {},
                    onResetComplete = { nav.popBackStack() },
                    onBack = { nav.popBackStack() },
                )
            }
        }
    }
    if (configure) LoginServerDialog(appContainer.appConfigRepository) { configure = false }
}

@Composable
internal fun LoginServerDialog(settings: AppConfigRepository, onClose: () -> Unit) {
    val jobs = rememberCoroutineScope()
    var address by remember { mutableStateOf(settings.getRemoteBaseUrl()) }
    var error by remember { mutableStateOf<String?>(null) }
    var saving by remember { mutableStateOf(false) }
    var confirmLocalDemo by remember { mutableStateOf(false) }

    fun save() {
        if (saving) return
        saving = true
        jobs.launch {
            settings.saveRemoteBaseUrl(address)
                .onSuccess { onClose() }
                .onFailure { error = it.message ?: "无法保存服务地址" }
            saving = false
        }
    }

    if (confirmLocalDemo) {
        ConfirmLocalDemoDialog(
            onConfirm = {
                confirmLocalDemo = false
                save()
            },
            onDismiss = { confirmLocalDemo = false },
        )
    } else AlertDialog(
        properties = DialogProperties(usePlatformDefaultWidth = false),
        modifier = Modifier.fillMaxWidth(0.92f),
        onDismissRequest = { if (!saving) onClose() },
        title = { Text("服务地址") },
        text = {
            OutlinedTextField(
                modifier = Modifier.fillMaxWidth().testTag("login_server_address_input"),
                value = address,
                onValueChange = { address = it; error = null },
                label = { Text("HTTPS BaseURL") },
                supportingText = { Text(error ?: "留空保存可返回本地演示") },
                isError = error != null,
                singleLine = true,
                enabled = !saving,
            )
        },
        confirmButton = {
            TextButton(enabled = !saving, onClick = {
                if (address.isBlank()) confirmLocalDemo = true else save()
            }) { Text("保存") }
        },
        dismissButton = {
            TextButton(enabled = !saving, onClick = { onClose() }) { Text("取消") }
        },
    )
}

@Composable
private fun SignedInBoard(appContainer: AppContainer, board: BoardModels) {
    val scope = rememberCoroutineScope()
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route

    val enabledQuickTabs by appContainer.appConfigRepository
        .observeEnabledQuickTabs()
        .collectAsStateWithLifecycle()

    // Hoist shared screen ViewModels so HomeHub category jumps immediately configure CompareScreen
    val compareVm: CompareViewModel = viewModel(
        viewModelStoreOwner = board,
        factory = CompareViewModel.factory(appContainer.priceRepository),
    )
    val quickVm: QuickTabViewModel = viewModel(
        viewModelStoreOwner = board,
        factory = QuickTabViewModel.factory(appContainer.priceRepository),
    )
    val perksVm: StudentPerksViewModel = viewModel(
        viewModelStoreOwner = board,
        factory = StudentPerksViewModel.factory(appContainer.studentPerkRepository),
    )
    val profileVm: ProfileViewModel = viewModel(
        viewModelStoreOwner = board,
        factory = ProfileViewModel.factory(
            authRepository = appContainer.authRepository,
            priceRepository = appContainer.priceRepository,
            appConfigRepository = appContainer.appConfigRepository,
        ),
    )

    LaunchedEffect(profileVm) { profileVm.checkOnStartup() }

    val allCandidateTabs = remember {
        listOf(
            BottomNavTab(
                route = AppRoutes.TAB_HOME,
                accent = Accent.BLUE,
                label = "主页",
                icon = Icons.Rounded.Home,
                testTag = "bottom_tab_home",
                isFixed = true,
            ),
            BottomNavTab(
                route = AppRoutes.TAB_COMPARE,
                accent = Accent.RED,
                label = "比价",
                icon = Icons.Rounded.CompareArrows,
                testTag = "bottom_tab_compare",
                isFixed = true,
            ),
            BottomNavTab(
                route = QuickTabId.WATCHLIST.route,
                accent = Accent.YELLOW,
                label = QuickTabId.WATCHLIST.label,
                icon = Icons.Rounded.Star,
                testTag = "bottom_tab_watchlist",
            ),
            BottomNavTab(
                route = QuickTabId.LOW_PRICE.route,
                accent = Accent.GREEN,
                label = QuickTabId.LOW_PRICE.label,
                icon = Icons.Rounded.LocalOffer,
                testTag = "bottom_tab_low_price",
            ),
            BottomNavTab(
                route = QuickTabId.MEMBERSHIP.route,
                accent = Accent.BLUE,
                label = QuickTabId.MEMBERSHIP.label,
                icon = Icons.Rounded.CardMembership,
                testTag = "bottom_tab_membership",
            ),
            BottomNavTab(
                route = QuickTabId.RELAY.route,
                accent = Accent.RED,
                label = QuickTabId.RELAY.label,
                icon = Icons.Rounded.Hub,
                testTag = "bottom_tab_relay",
            ),
            BottomNavTab(
                route = QuickTabId.OFFICIAL_PRICE.route,
                accent = Accent.BLUE,
                label = QuickTabId.OFFICIAL_PRICE.label,
                icon = Icons.Rounded.Public,
                testTag = "bottom_tab_official_price",
            ),
            BottomNavTab(
                route = QuickTabId.STUDENT.route,
                accent = Accent.GREEN,
                label = QuickTabId.STUDENT.label,
                icon = Icons.Rounded.School,
                testTag = "bottom_tab_perks",
            ),
            BottomNavTab(
                route = QuickTabId.ORDERS.route,
                accent = Accent.YELLOW,
                label = QuickTabId.ORDERS.label,
                icon = Icons.Rounded.ReceiptLong,
                testTag = "bottom_tab_orders",
            ),
            BottomNavTab(
                route = QuickTabId.LATENCY.route,
                accent = Accent.RED,
                label = QuickTabId.LATENCY.label,
                icon = Icons.Rounded.Speed,
                testTag = "bottom_tab_latency",
            ),
            BottomNavTab(
                route = QuickTabId.LIFE_DEALS.route,
                accent = Accent.BLUE,
                label = QuickTabId.LIFE_DEALS.label,
                icon = Icons.Rounded.Redeem,
                testTag = "bottom_tab_life_deals",
            ),
            BottomNavTab(
                route = AppRoutes.TAB_PROFILE,
                accent = Accent.GREEN,
                label = "我的",
                icon = Icons.Rounded.Person,
                testTag = "bottom_tab_profile",
                isFixed = true,
            ),
        )
    }

    val enabledRoutes = remember(enabledQuickTabs) {
        buildSet {
            allCandidateTabs.forEach { if (it.isFixed) add(it.route) }
            enabledQuickTabs.forEach { add(it.route) }
        }
    }

    // Secondary pages handle their own system navigation inset without the dock.
    val showBottomBar = currentRoute in AppRoutes.ALL_TAB_ROUTES

    fun switchToDockTab(targetRoute: String, restoreTabState: Boolean = true) {
        if (targetRoute !in enabledRoutes) return
        if (currentRoute == targetRoute) return
        navController.navigate(targetRoute) {
            popUpTo(AppRoutes.TAB_HOME) {
                inclusive = false
                saveState = true
            }
            launchSingleTop = true
            restoreState = restoreTabState
        }
    }

    fun openFeatureEntry(tabId: QuickTabId) {
        if (tabId.route in enabledRoutes) {
            switchToDockTab(tabId.route)
        } else {
            navController.navigate(AppRoutes.subPage(tabId)) {
                launchSingleTop = true
            }
        }
    }

    fun openCategoryFromHome(target: HomeCategoryTarget) {
        when (target) {
            HomeCategoryTarget.AI_SUBSCRIPTION -> {
                compareVm.openCategoryFromHome("AI订阅")
                switchToDockTab(AppRoutes.TAB_COMPARE, restoreTabState = false)
            }

            HomeCategoryTarget.CLOUD_DRIVE -> {
                compareVm.openCategoryFromHome("网盘")
                switchToDockTab(AppRoutes.TAB_COMPARE, restoreTabState = false)
            }

            HomeCategoryTarget.MEDIA_OFFICE -> {
                compareVm.openCategoryFromHome("影音办公")
                switchToDockTab(AppRoutes.TAB_COMPARE, restoreTabState = false)
            }

            HomeCategoryTarget.RELAY_COMPUTE -> {
                compareVm.openRelayTabFromHome()
                switchToDockTab(AppRoutes.TAB_COMPARE, restoreTabState = false)
            }

            HomeCategoryTarget.EDU_PERKS -> {
                openFeatureEntry(QuickTabId.STUDENT)
            }

            HomeCategoryTarget.OFFICIAL_MSRP -> {
                openFeatureEntry(QuickTabId.OFFICIAL_PRICE)
            }
        }
    }

    // Safety fallback: if a pinned optional Dock tab is currently active and gets disabled,
    // smoothly return to 比价 Tab.
    LaunchedEffect(enabledRoutes, currentRoute) {
        if (currentRoute != null && currentRoute in AppRoutes.ALL_TAB_ROUTES && currentRoute !in enabledRoutes) {
            navController.navigate(AppRoutes.TAB_COMPARE) {
                popUpTo(AppRoutes.TAB_HOME) {
                    inclusive = false
                    saveState = false
                }
                launchSingleTop = true
            }
        }
    }

    val hazeState = remember { HazeState() }

    Box(modifier = Modifier.fillMaxSize()) {
        val activeRoute = if (currentRoute == AppRoutes.SUBPAGE_PATTERN) {
            val name = backStackEntry?.arguments?.getString(AppRoutes.ARG_TAB_ID)
            QuickTabId.entries.firstOrNull { it.name == name }?.route
        } else currentRoute
        AmbientBackground(
            activeRoute = activeRoute,
            accent = allCandidateTabs.firstOrNull { it.route == activeRoute }?.accent ?: Accent.YELLOW,
        )
        Box(
            modifier = Modifier
                .fillMaxSize()
                .hazeSource(state = hazeState),
        ) {
            NavHost(
                navController = navController,
                startDestination = AppRoutes.TAB_HOME,
                modifier = Modifier.fillMaxSize(),
                enterTransition = { fadeIn(tween(120)) },
                exitTransition = { fadeOut(tween(100)) },
                popEnterTransition = { fadeIn(tween(120)) },
                popExitTransition = { fadeOut(tween(100)) },
            ) {
            // Fixed Tab 1 (Default Start): 主页（纯导航，不显示报价列表）
            composable(AppRoutes.TAB_HOME) {
                val quickState by quickVm.uiState.collectAsStateWithLifecycle()
                val compareState by compareVm.uiState.collectAsStateWithLifecycle()
                HomeHubScreen(
                    isRefreshing = compareState.isRefreshing,
                    onRefresh = {
                        compareVm.refresh()
                        quickVm.ensureOffersObserved()
                    },
                    membershipCount = quickState.membershipOffers.size,
                    enabledQuickTabs = enabledQuickTabs,
                    onToggleTab = { tab ->
                        scope.launch { appContainer.appConfigRepository.toggleQuickTab(tab) }
                    },
                    onReplaceTab = { old, new ->
                        scope.launch { appContainer.appConfigRepository.replaceQuickTab(old, new) }
                    },
                    onFeatureClick = ::openFeatureEntry,
                    onCategoryClick = ::openCategoryFromHome,
                )
            }

            // Fixed Tab 2: 比价
            composable(AppRoutes.TAB_COMPARE) {
                CompareScreen(
                    viewModel = compareVm,
                    onOfferClick = { spuId ->
                        navController.navigate(AppRoutes.offerDetail(spuId))
                    },
                )
            }

            // Optional Quick Tab 1: 关注
            composable(AppRoutes.TAB_WATCHLIST) {
                WatchlistQuickScreen(
                    viewModel = quickVm,
                    onOfferClick = { spuId -> navController.navigate(AppRoutes.offerDetail(spuId)) },
                )
            }

            // Optional Quick Tab 2: 低价
            composable(AppRoutes.TAB_LOW_PRICE) {
                LowPriceQuickScreen(
                    viewModel = quickVm,
                    onOfferClick = { spuId -> navController.navigate(AppRoutes.offerDetail(spuId)) },
                )
            }

            // Optional Quick Tab 3: 会员
            composable(AppRoutes.TAB_MEMBERSHIP) {
                MembershipQuickScreen(
                    viewModel = quickVm,
                    onOfferClick = { spuId -> navController.navigate(AppRoutes.offerDetail(spuId)) },
                )
            }

            // Optional Quick Tab 4: 中转
            composable(AppRoutes.TAB_RELAY) {
                RelayQuickScreen(compareViewModel = compareVm)
            }

            // Optional Quick Tab 5: 定价
            composable(AppRoutes.TAB_OFFICIAL_PRICE) {
                OfficialPriceQuickScreen(viewModel = quickVm)
            }

            // Optional Quick Tab 6: 学生
            composable(AppRoutes.TAB_STUDENT_PERKS) {
                StudentPerksScreen(viewModel = perksVm)
            }

            // Optional Quick Tab 7: 订单
            composable(AppRoutes.TAB_ORDERS) {
                OrdersQuickScreen(viewModel = quickVm)
            }

            // Optional Quick Tab 8: 测速
            composable(AppRoutes.TAB_LATENCY) {
                LatencyQuickScreen(viewModel = quickVm)
            }

            composable(AppRoutes.TAB_LIFE_DEALS) {
                LifeDealsQuickScreen(viewModel = quickVm)
            }

            // Secondary sub-pages for unpinned quick functions (top-left ← back + persistent Dock)
            composable(
                route = AppRoutes.SUBPAGE_PATTERN,
                arguments = listOf(
                    navArgument(AppRoutes.ARG_TAB_ID) { type = NavType.StringType },
                ),
            ) { entry ->
                val tabIdName = entry.arguments?.getString(AppRoutes.ARG_TAB_ID).orEmpty()
                val tabId = QuickTabId.entries.firstOrNull { it.name == tabIdName }
                    ?: QuickTabId.WATCHLIST
                val onBack: () -> Unit = { navController.popBackStack() }

                when (tabId) {
                    QuickTabId.WATCHLIST -> WatchlistQuickScreen(
                        viewModel = quickVm,
                        onOfferClick = { spuId -> navController.navigate(AppRoutes.offerDetail(spuId)) },
                        onBack = onBack,
                    )

                    QuickTabId.LOW_PRICE -> LowPriceQuickScreen(
                        viewModel = quickVm,
                        onOfferClick = { spuId -> navController.navigate(AppRoutes.offerDetail(spuId)) },
                        onBack = onBack,
                    )

                    QuickTabId.MEMBERSHIP -> MembershipQuickScreen(
                        viewModel = quickVm,
                        onOfferClick = { spuId -> navController.navigate(AppRoutes.offerDetail(spuId)) },
                        onBack = onBack,
                    )

                    QuickTabId.RELAY -> RelayQuickScreen(
                        compareViewModel = compareVm,
                        onBack = onBack,
                    )

                    QuickTabId.OFFICIAL_PRICE -> OfficialPriceQuickScreen(
                        viewModel = quickVm,
                        onBack = onBack,
                    )

                    QuickTabId.STUDENT -> StudentPerksScreen(
                        viewModel = perksVm,
                        onBack = onBack,
                    )

                    QuickTabId.ORDERS -> OrdersQuickScreen(
                        viewModel = quickVm,
                        onBack = onBack,
                    )

                    QuickTabId.LIFE_DEALS -> LifeDealsQuickScreen(
                        viewModel = quickVm,
                        onBack = onBack,
                    )

                    QuickTabId.LATENCY -> LatencyQuickScreen(
                        viewModel = quickVm,
                        onBack = onBack,
                    )
                }
            }

            // Detail Page (keeps persistent bottom Dock + top-left ← back)
            composable(
                route = AppRoutes.OFFER_DETAIL_PATTERN,
                arguments = listOf(
                    navArgument(AppRoutes.ARG_SPU_ID) { type = NavType.StringType },
                ),
            ) { entry ->
                val spuId = entry.arguments?.getString(AppRoutes.ARG_SPU_ID).orEmpty()
                val detailVm: OfferDetailViewModel = viewModel(
                    key = "offer_detail_$spuId",
                    factory = OfferDetailViewModel.factory(spuId, appContainer.priceRepository),
                )
                OfferDetailScreen(
                    viewModel = detailVm,
                    onBack = { navController.popBackStack() },
                )
            }

            // Fixed Last Tab: 我的
            composable(AppRoutes.TAB_PROFILE) {
                ProfileScreen(
                    viewModel = profileVm,
                    onSignedOut = {}, // Session flow owns sign-out navigation.
                )
            }
            }
        }

        if (showBottomBar) {
            FloatingGlassDock(
                allCandidateTabs = allCandidateTabs,
                enabledRoutes = enabledRoutes,
                currentRoute = currentRoute,
                onSelectTab = { tab -> switchToDockTab(tab.route) },
                hazeState = hazeState,
                modifier = Modifier.align(Alignment.BottomCenter),
            )
        }

        ObserveAppUpdateDialog(profileVm)
    }
}

@Composable
private fun ObserveAppUpdateDialog(profileVm: ProfileViewModel) {
    val state by profileVm.uiState.collectAsStateWithLifecycle()
    state.updateInfo?.let { AppUpdateDialog(it, state, profileVm) }
}
