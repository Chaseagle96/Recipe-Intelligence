import SwiftUI

struct DiscoverView: View {
    @Environment(\.scenePhase) private var scenePhase
    @EnvironmentObject private var appModel: AppModel
    @State private var detailRecipe: RemoteRecipe?
    @StateObject private var ingredientFeed = IngredientFeedModel()
    @State private var showIngredientPicker = false

    private var activeRecipes: [RemoteRecipe] {
        ingredientFeed.activeIngredient == nil ? appModel.deck : ingredientFeed.recipes
    }

    private var isCurrentFeedLoading: Bool {
        ingredientFeed.activeIngredient == nil ? appModel.isLoading : ingredientFeed.isLoading
    }

    var body: some View {
        GeometryReader { proxy in
            ScrollView(.vertical, showsIndicators: false) {
                VStack(spacing: 14) {
                    verticalSelector
                    refreshStatus

                    if isCurrentFeedLoading && activeRecipes.isEmpty {
                        Spacer(minLength: 120)
                        ProgressView("Finding great recipes…")
                            .controlSize(.large)
                        Spacer(minLength: 120)
                    } else if let recipe = activeRecipes.first {
                        deck(recipe)
                            .frame(height: max(520, proxy.size.height - 92))
                            .task(id: recipe.recipeID) {
                                if ingredientFeed.activeIngredient == nil {
                                    await appModel.prefetchIfNeeded(recipe)
                                }
                            }
                    } else {
                        emptyState
                            .frame(minHeight: max(460, proxy.size.height - 110))
                    }
                }
                .frame(maxWidth: .infinity)
                .frame(minHeight: proxy.size.height, alignment: .top)
                .padding(.horizontal)
                .padding(.bottom, 12)
            }
            .refreshable {
                await refreshCurrentFeed()
            }
        }
        .recipeScreenBackground()
        .navigationTitle("Discover")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItemGroup(placement: .topBarTrailing) {
                if appModel.canUndo {
                    Button("Undo", systemImage: "arrow.uturn.backward", action: undoDecision)
                        .accessibilityIdentifier("discover.undo")
                }
                NavigationLink {
                    ProfileView()
                } label: {
                    Label("Taste profile", systemImage: "person.2")
                }
                .accessibilityIdentifier("discover.tasteProfile")
                Button {
                    Task { await refreshCurrentFeed() }
                } label: {
                    Label("Refresh rankings", systemImage: "arrow.clockwise")
                }
                .disabled(appModel.isRefreshingFeed || isCurrentFeedLoading)
                .accessibilityIdentifier("discover.refresh")
                .accessibilityValue(appModel.isRefreshingFeed || ingredientFeed.isLoading ? "Refreshing" : "")
            }
        }
        .sheet(item: $detailRecipe) { recipe in
            NavigationStack { RemoteRecipeDetailView(recipe: recipe) }
        }
        .sheet(isPresented: $showIngredientPicker) {
            IngredientPickerSheet(
                selectedIngredient: ingredientFeed.activeIngredient,
                onApply: { ingredient in
                    guard let vertical = appModel.selectedVertical else { return }
                    Task { await applyIngredient(ingredient, to: vertical) }
                },
                onClear: { ingredientFeed.clear() }
            )
        }
        .onChange(of: appModel.activeProfileID) { _, _ in
            ingredientFeed.clear()
        }
        .task(id: scenePhase) {
            if scenePhase == .active, ingredientFeed.activeIngredient != nil {
                await refreshCurrentFeed()
            }
        }
        .animation(.snappy, value: activeRecipes.first?.recipeID)
        .recipeToolbarBehavior()
    }

    @ViewBuilder
    private var refreshStatus: some View {
        if ingredientFeed.activeIngredient != nil && ingredientFeed.isLoading {
            Label("Checking matching recipes…", systemImage: "arrow.triangle.2.circlepath")
                .font(.footnote.weight(.semibold))
                .accessibilityIdentifier("discover.refreshStatus")
        } else if ingredientFeed.activeIngredient == nil, appModel.isRefreshingFeed {
            Label("Checking for new rankings…", systemImage: "arrow.triangle.2.circlepath")
                .font(.footnote.weight(.semibold))
                .padding(.horizontal, 12)
                .padding(.vertical, 8)
                .recipeGlassSurface(cornerRadius: 16)
                .accessibilityIdentifier("discover.refreshStatus")
        } else if activeRecipes.first?.isArchivedListing == true {
            Label(FeedRefreshMessaging.archivedRecipes, systemImage: "clock")
                .font(.footnote.weight(.medium))
                .accessibilityIdentifier("discover.archiveStatus")
        } else if ingredientFeed.activeIngredient == nil, let message = appModel.feedStatusMessage {
            Text(message)
                .font(.footnote.weight(.medium))
                .foregroundStyle(.secondary)
                .padding(.horizontal, 12)
                .padding(.vertical, 8)
                .recipeGlassSurface(cornerRadius: 16)
                .accessibilityIdentifier("discover.refreshStatus")
        }
    }

    private var verticalSelector: some View {
        RecipeGlassGroup(spacing: 8) {
            HStack(spacing: 8) {
                Menu {
                    ForEach(appModel.verticals) { vertical in
                        Button {
                            Task { await selectMethod(vertical) }
                        } label: {
                            Label(vertical.name, systemImage: appModel.selectedVertical?.id == vertical.id
                                ? "checkmark" : vertical.icon)
                        }
                        .accessibilityIdentifier("method.\(vertical.id)")
                    }
                } label: {
                    filterLabel("Method", value: appModel.selectedVertical?.name ?? "Choose", icon: "slider.horizontal.3")
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Method, \(appModel.selectedVertical?.name ?? "Choose method")")
                .accessibilityIdentifier("discover.method")

                Button {
                    showIngredientPicker = true
                } label: {
                    filterLabel("Ingredient", value: ingredientFeed.activeIngredient ?? "Any", icon: "carrot.fill")
                }
                .buttonStyle(.plain)
                .disabled(appModel.selectedVertical == nil)
                .accessibilityLabel("Ingredient, \(ingredientFeed.activeIngredient ?? "Any")")
                .accessibilityIdentifier("discover.ingredient")
            }
        }
        .padding(.vertical, 4)
    }

    private func filterLabel(_ title: String, value: String, icon: String) -> some View {
        HStack(spacing: 8) {
            Image(systemName: icon)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                Text(value).font(.subheadline.weight(.semibold)).lineLimit(1)
            }
            Spacer(minLength: 0)
            Image(systemName: "chevron.down").font(.caption2)
        }
        .padding(.horizontal, 10)
        .frame(maxWidth: .infinity, minHeight: 50)
        .recipeGlassSurface(cornerRadius: 18, interactive: true)
    }

    private func selectMethod(_ vertical: RecipeVertical) async {
        let ingredient = ingredientFeed.activeIngredient
        ingredientFeed.clear()
        await appModel.selectVertical(vertical)
        guard let ingredient, appModel.selectedVertical?.id == vertical.id else { return }
        await applyIngredient(ingredient, to: vertical)
    }

    private func applyIngredient(_ ingredient: String, to vertical: RecipeVertical) async {
        guard appModel.selectedVertical?.id == vertical.id else { return }
        await ingredientFeed.load(vertical: vertical, ingredient: ingredient, excludedIDs: appModel.handledRecipeIDs)
    }

    private func refreshCurrentFeed() async {
        if let ingredient = ingredientFeed.activeIngredient, let vertical = appModel.selectedVertical {
            await applyIngredient(ingredient, to: vertical)
        } else {
            await appModel.refreshCurrentFeed(trigger: .manual)
        }
    }

    private func decide(_ decision: RecipeDecision, recipe: RemoteRecipe) {
        appModel.handleDecision(decision, recipe: recipe, fromIngredientFeed: ingredientFeed.activeIngredient != nil)
        ingredientFeed.remove(recipe)
    }

    private func undoDecision() {
        if let restored = appModel.undoLastDecision(), restored.verticalID == appModel.selectedVertical?.id {
            ingredientFeed.restore(restored)
        }
    }

    @ViewBuilder
    private func deck(_ topRecipe: RemoteRecipe) -> some View {
        VStack(spacing: 14) {
            ZStack {
                ForEach(Array(activeRecipes.prefix(3).enumerated()).reversed(), id: \.element.recipeID) { index, recipe in
                    RecipeCardView(
                        recipe: recipe,
                        isTop: index == 0,
                        onDecision: { decision in decide(decision, recipe: recipe) },
                        onDetails: {
                            appModel.recordOpened(recipe)
                            detailRecipe = recipe
                        }
                    )
                    .scaleEffect(1 - CGFloat(index) * 0.035)
                    .offset(y: CGFloat(index) * 8)
                    .zIndex(Double(10 - index))
                }
            }
            .frame(maxHeight: .infinity)

            RecipeGlassGroup(spacing: 12) {
                HStack(spacing: 12) {
                    actionButton("Skip", systemImage: "xmark", identifier: "discover.skip") {
                        decide(.skip, recipe: topRecipe)
                    }
                    actionButton("Not Now", systemImage: "clock", identifier: "discover.notNow") {
                        decide(.notNow, recipe: topRecipe)
                    }
                    actionButton("Save", systemImage: "heart.fill", identifier: "discover.save", prominent: true) {
                        decide(.save, recipe: topRecipe)
                    }
                    actionButton("Details", systemImage: "info.circle", identifier: "discover.details") {
                        appModel.recordOpened(topRecipe)
                        detailRecipe = topRecipe
                    }
                }
            }
            .frame(maxWidth: .infinity)
        }
    }

    @ViewBuilder
    private func actionButton(
        _ title: String,
        systemImage: String,
        identifier: String,
        prominent: Bool = false,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            actionButtonLabel(title, systemImage: systemImage)
        }
        .recipeGlassButton(prominent: prominent)
        .accessibilityIdentifier(identifier)
    }

    private func actionButtonLabel(_ title: String, systemImage: String) -> some View {
        VStack(spacing: 5) {
            Image(systemName: systemImage).font(.title2)
            Text(title).font(.caption.weight(.semibold))
        }
        .frame(maxWidth: .infinity, minHeight: 56)
    }

    private var emptyState: some View {
        ContentUnavailableView {
            Label(ingredientFeed.activeIngredient == nil ? "You’re caught up" : "No matching recipes",
                  systemImage: ingredientFeed.activeIngredient == nil ? "checkmark.circle" : "magnifyingglass")
        } description: {
            if ingredientFeed.activeIngredient != nil {
                Text(ingredientFeed.errorMessage ?? "Try another ingredient or clear the filter.")
            } else {
                Text(appModel.errorMessage ?? "Try another method, or come back after Recipe Intelligence finds more recipes.")
            }
        } actions: {
            Button("Try Again") {
                Task {
                    if ingredientFeed.activeIngredient == nil {
                        await appModel.retry()
                    } else {
                        await refreshCurrentFeed()
                    }
                }
            }
                .recipeGlassButton(prominent: true)
        }
        .frame(maxHeight: .infinity)
    }
}

private struct RecipeCardView: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let recipe: RemoteRecipe
    let isTop: Bool
    let onDecision: (RecipeDecision) -> Void
    let onDetails: () -> Void
    @State private var offset: CGSize = .zero

    var body: some View {
        GeometryReader { proxy in
            VStack(spacing: 0) {
                RemoteRecipeImage(url: recipe.photoURL, title: recipe.title)
                    .frame(height: min(370, proxy.size.height * 0.60))
                    .clipped()
                    .overlay(alignment: .topLeading) {
                        Text(recipe.rankingLabel)
                            .font(.caption.weight(.bold))
                            .padding(.horizontal, 11)
                            .padding(.vertical, 8)
                            .recipeGlassSurface(cornerRadius: 18)
                            .padding(12)
                    }

                VStack(alignment: .leading, spacing: 10) {
                    Text(recipe.title)
                        .font(.title2.bold())
                        .lineLimit(3)
                        .minimumScaleFactor(0.8)

                    HStack(spacing: 10) {
                        Label(String(format: "%.1f", recipe.rating), systemImage: "star.fill")
                        Text("\(recipe.ratingCount.formatted()) ratings")
                        if !recipe.evidenceGrade.isEmpty { Text("Evidence \(recipe.evidenceGrade)") }
                    }
                    .font(.subheadline)
                    .foregroundStyle(.secondary)

                    Text(recipe.source)
                        .font(.subheadline.weight(.medium))
                    if !recipe.categories.isEmpty {
                        Text(recipe.categories.prefix(3).joined(separator: " · "))
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                    Text(recipe.confidenceLabel)
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(16)
            }
            .recipeGlassSurface(cornerRadius: 30, interactive: isTop)
            .clipShape(RoundedRectangle(cornerRadius: 30, style: .continuous))
            .shadow(color: .black.opacity(0.08), radius: 14, y: 7)
            .overlay(alignment: offset.width >= 40 ? .topLeading : .topTrailing) {
                if isTop && abs(offset.width) >= 40 {
                    Text(offset.width > 0 ? "SAVE" : "NOPE")
                        .font(.title.bold())
                        .foregroundStyle(offset.width > 0 ? .green : .red)
                        .padding(24)
                        .rotationEffect(.degrees(offset.width > 0 ? -8 : 8))
                }
            }
            .offset(offset)
            .rotationEffect(.degrees(isTop ? Double(offset.width / 24) : 0))
            .contentShape(Rectangle())
            .onTapGesture { if isTop { onDetails() } }
            .gesture(dragGesture, including: isTop ? .all : .none)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(recipe.title). \(recipe.rankingLabel). Rating \(String(format: "%.1f", recipe.rating)) from \(recipe.ratingCount) ratings. \(recipe.confidenceLabel).")
        .accessibilityHint("Swipe right to save or left to skip. The buttons below provide the same actions.")
        .accessibilityAction(named: "Save") { onDecision(.save) }
        .accessibilityAction(named: "Skip") { onDecision(.skip) }
        .accessibilityAction(named: "Not Now") { onDecision(.notNow) }
        .accessibilityAction(named: "Details") { onDetails() }
    }

    private var dragGesture: some Gesture {
        DragGesture(minimumDistance: 16)
            .onChanged { value in offset = value.translation }
            .onEnded { value in
                let threshold: CGFloat = 120
                if value.translation.width > threshold {
                    complete(.save)
                } else if value.translation.width < -threshold {
                    complete(.skip)
                } else {
                    if reduceMotion { offset = .zero }
                    else { withAnimation(.spring(response: 0.3, dampingFraction: 0.8)) { offset = .zero } }
                }
            }
    }

    private func complete(_ decision: RecipeDecision) {
        if reduceMotion {
            offset = .zero
            onDecision(decision)
        } else {
            withAnimation(.easeOut(duration: 0.18)) { offset.width = decision == .save ? 700 : -700 }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.16) { onDecision(decision); offset = .zero }
        }
    }
}
