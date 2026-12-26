import dataProvider from "@refinedev/simple-rest"
import { Refine } from "@refinedev/core"
import routerProvider from "@refinedev/react-router"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { BrowserRouter, Navigate, Route, Routes } from "react-router"

import { LibraryBrowseFiltersProvider } from "@/context/library-browse-filters"
import { LibraryFeatureDrawerProvider } from "@/context/library-feature-drawer"
import { LibraryProjectsLayoutProvider } from "@/context/library-projects-layout"
import { LibrarySelectionProvider } from "@/context/library-selection"
import { ClosePromptDialog } from "@/components/desktop/close-prompt-dialog"
import { AppLayout } from "@/components/layout/app-layout"
import { SettingsLayout } from "@/components/layout/settings-layout"
import { BOARD_NAV_ENABLED } from "@/config/feature-flags"
import { ProjectBoardPage } from "@/pages/projects/board"
import { LibraryRedirect } from "@/components/routing/library-redirect"
import { LibraryHomePage } from "@/pages/library/home"
import { ProjectLibraryLayout } from "@/pages/library/library-layout"
import { ProjectLibrariesHomePage } from "@/pages/project-libraries/home"
import { ProjectDetailPage } from "@/pages/projects/detail"
import {
  DiscoveryLayout,
  DiscoveryIndexRedirect,
  DiscoveryRoutePlaceholder,
} from "@/pages/discovery/layout"
import { ContentFactoryLibraryRedirect } from "@/pages/content-factory/library-redirect"
import { ContentFactoryRedirect } from "@/pages/content-factory/redirect"
import { ProjectPromotionPage } from "@/pages/content-factory/project-promotion"
import { ThemeProvider } from "@/components/theme-provider"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ThemeAwareToaster } from "@/components/theme-aware-toaster"
import { WelcomeGate } from "@/components/welcome/welcome-gate"
import { GithubSettingsDialogProvider } from "@/context/github-settings-dialog"
import { TranslationSettingsDialogProvider } from "@/context/translation-settings-dialog"
import { DesktopSettingsDialogProvider } from "@/context/desktop-settings-dialog"
import { isDailyTrendingPopupView } from "@/lib/desktop-shell"
import { DailyTrendingPopup } from "@/pages/desktop/daily-trending-popup"

const queryClient = new QueryClient()

export default function App() {
  if (typeof window !== "undefined" && isDailyTrendingPopupView()) {
    return (
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <DailyTrendingPopup />
        </QueryClientProvider>
      </ThemeProvider>
    )
  }

  return (
    <ThemeProvider>
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={200}>
        <ThemeAwareToaster position="top-center" richColors duration={2200} />
        <BrowserRouter>
          <LibrarySelectionProvider>
            <LibraryBrowseFiltersProvider>
            <LibraryFeatureDrawerProvider>
              <LibraryProjectsLayoutProvider>
                <Refine
                routerProvider={routerProvider}
                dataProvider={dataProvider("/api")}
                resources={[
                  {
                    name: "projects",
                    list: BOARD_NAV_ENABLED ? "/projects/board" : "/libraries",
                    meta: { label: "项目" },
                  },
                ]}
              >
                <GithubSettingsDialogProvider>
                <TranslationSettingsDialogProvider>
                <DesktopSettingsDialogProvider>
                <ClosePromptDialog />
                <WelcomeGate>
                <Routes>
                  <Route path="/settings/*" element={<SettingsLayout />} />
                  <Route path="/ai" element={<Navigate to="/settings/ai" replace />} />
                  <Route path="/" element={<AppLayout />}>
                    <Route index element={<LibraryRedirect />} />
                    <Route path="library" element={<LibraryRedirect />} />
                    <Route path="libraries" element={<ProjectLibrariesHomePage />} />
                    <Route path="libraries/:libraryId" element={<ProjectLibraryLayout />}>
                      <Route index element={<LibraryHomePage />} />
                      <Route
                        path="content-factory"
                        element={<ContentFactoryLibraryRedirect />}
                      />
                      <Route
                        path="content-factory/project-promotion"
                        element={<ProjectPromotionPage />}
                      />
                      <Route
                        path="content-factory/project-promotion/:draftId"
                        element={<ProjectPromotionPage />}
                      />
                    </Route>
                    <Route path="content-factory" element={<ContentFactoryRedirect />} />
                    <Route path="discovery" element={<DiscoveryLayout />}>
                      <Route index element={<DiscoveryIndexRedirect />} />
                      <Route path="r/:owner/:repo" element={<DiscoveryRoutePlaceholder />} />
                      <Route path=":channelId" element={<DiscoveryRoutePlaceholder />} />
                    </Route>
                    <Route
                      path="projects/board"
                      element={
                        BOARD_NAV_ENABLED ? (
                          <ProjectBoardPage />
                        ) : (
                          <Navigate to="/libraries" replace />
                        )
                      }
                    />
                    <Route path="projects/:id" element={<ProjectDetailPage />} />
                    <Route
                      path="projects"
                      element={
                        <Navigate to={BOARD_NAV_ENABLED ? "/projects/board" : "/libraries"} replace />
                      }
                    />
                  </Route>
                </Routes>
                </WelcomeGate>
                </DesktopSettingsDialogProvider>
                </TranslationSettingsDialogProvider>
                </GithubSettingsDialogProvider>
                </Refine>
              </LibraryProjectsLayoutProvider>
            </LibraryFeatureDrawerProvider>
            </LibraryBrowseFiltersProvider>
          </LibrarySelectionProvider>
        </BrowserRouter>
      </TooltipProvider>
    </QueryClientProvider>
    </ThemeProvider>
  )
}
